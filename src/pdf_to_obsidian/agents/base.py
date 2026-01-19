"""
Base agent class and interfaces for the multi-agent architecture.

Defines the standard contract for all processing agents and provides
common functionality for lifecycle management, error handling, and metrics.

Copyright (C) 2024 C Tech Solutions LLC. All rights reserved.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, TypeVar
from uuid import UUID, uuid4

from pydantic import BaseModel

from ..utils.logging import AgentLogger


class AgentStatus(str, Enum):
    """Agent lifecycle status."""
    
    IDLE = "idle"
    INITIALIZING = "initializing"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class AgentMetrics:
    """Metrics collected during agent execution."""
    
    start_time: float | None = None
    end_time: float | None = None
    items_processed: int = 0
    items_failed: int = 0
    bytes_processed: int = 0
    custom_metrics: dict[str, Any] = field(default_factory=dict)
    
    @property
    def duration_ms(self) -> float | None:
        """Calculate execution duration in milliseconds."""
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time) * 1000
        return None
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate as percentage."""
        total = self.items_processed + self.items_failed
        if total == 0:
            return 100.0
        return (self.items_processed / total) * 100
    
    def record_metric(self, name: str, value: Any) -> None:
        """Record a custom metric."""
        self.custom_metrics[name] = value


@dataclass
class AgentResult(Generic[TypeVar("T")]):
    """Result wrapper for agent execution."""
    
    success: bool
    data: Any | None = None
    error: str | None = None
    metrics: AgentMetrics = field(default_factory=AgentMetrics)
    
    @classmethod
    def ok(cls, data: Any, metrics: AgentMetrics | None = None) -> "AgentResult":
        """Create a successful result."""
        return cls(success=True, data=data, metrics=metrics or AgentMetrics())
    
    @classmethod
    def fail(cls, error: str, metrics: AgentMetrics | None = None) -> "AgentResult":
        """Create a failed result."""
        return cls(success=False, error=error, metrics=metrics or AgentMetrics())


# Type variable for agent input/output types
InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


class BaseAgent(ABC, Generic[InputT, OutputT]):
    """
    Abstract base class for all processing agents.
    
    Provides common functionality for lifecycle management, logging,
    metrics collection, and error handling. Subclasses must implement
    the `process` method with their specific logic.
    
    Type Parameters:
        InputT: Type of input data the agent processes
        OutputT: Type of output data the agent produces
    """
    
    def __init__(self, name: str, agent_id: UUID | None = None):
        """
        Initialize the agent.
        
        Args:
            name: Human-readable agent name for logging
            agent_id: Optional unique identifier (generated if not provided)
        """
        self.name = name
        self.agent_id = agent_id or uuid4()
        self.status = AgentStatus.IDLE
        self.metrics = AgentMetrics()
        self.logger = AgentLogger(name, str(self.agent_id)[:8])
        self._is_initialized = False
    
    @property
    def is_ready(self) -> bool:
        """Check if agent is ready to process."""
        return self._is_initialized and self.status in (AgentStatus.IDLE, AgentStatus.COMPLETED)
    
    async def initialize(self) -> None:
        """
        Initialize agent resources.
        
        Override in subclasses for custom initialization logic.
        Called once before first processing.
        """
        self.status = AgentStatus.INITIALIZING
        self.logger.info("Initializing agent")
        
        # Subclass initialization hook
        await self._on_initialize()
        
        self._is_initialized = True
        self.status = AgentStatus.IDLE
        self.logger.info("Agent initialized")
    
    async def _on_initialize(self) -> None:
        """Hook for subclass-specific initialization."""
        pass
    
    async def execute(self, input_data: InputT) -> AgentResult[OutputT]:
        """
        Execute the agent's processing with full lifecycle management.
        
        Handles initialization check, metrics collection, error handling,
        and status updates.
        
        Args:
            input_data: Input data to process
            
        Returns:
            AgentResult containing output data or error information
        """
        # Ensure initialization
        if not self._is_initialized:
            await self.initialize()
        
        # Reset metrics for this execution
        self.metrics = AgentMetrics()
        self.metrics.start_time = time.time()
        self.status = AgentStatus.PROCESSING
        
        self.logger.task_start(f"Processing {self.name}")
        
        try:
            # Execute the actual processing
            result = await self.process(input_data)
            
            self.metrics.end_time = time.time()
            self.status = AgentStatus.COMPLETED
            
            self.logger.task_complete(
                f"Processing {self.name}",
                duration_ms=self.metrics.duration_ms,
                items_processed=self.metrics.items_processed,
            )
            
            return AgentResult.ok(result, self.metrics)
            
        except Exception as e:
            self.metrics.end_time = time.time()
            self.status = AgentStatus.FAILED
            error_msg = f"{type(e).__name__}: {str(e)}"
            
            self.logger.task_failed(f"Processing {self.name}", error=error_msg)
            
            return AgentResult.fail(error_msg, self.metrics)
    
    @abstractmethod
    async def process(self, input_data: InputT) -> OutputT:
        """
        Process input data and produce output.
        
        Must be implemented by subclasses with specific processing logic.
        
        Args:
            input_data: Input data to process
            
        Returns:
            Processed output data
            
        Raises:
            Any exception on processing failure
        """
        raise NotImplementedError
    
    async def cleanup(self) -> None:
        """
        Clean up agent resources.
        
        Override in subclasses for custom cleanup logic.
        """
        self.logger.info("Cleaning up agent")
        await self._on_cleanup()
        self.status = AgentStatus.IDLE
    
    async def _on_cleanup(self) -> None:
        """Hook for subclass-specific cleanup."""
        pass
    
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, id={str(self.agent_id)[:8]}, status={self.status.value})"


class AgentPipeline:
    """
    Pipeline for chaining multiple agents together.
    
    Allows sequential execution of agents where each agent's output
    becomes the next agent's input.
    """
    
    def __init__(self, name: str, agents: list[BaseAgent] | None = None):
        """
        Initialize pipeline.
        
        Args:
            name: Pipeline name for logging
            agents: Optional list of agents in execution order
        """
        self.name = name
        self.agents: list[BaseAgent] = agents or []
        self.logger = AgentLogger(f"Pipeline:{name}")
    
    def add_agent(self, agent: BaseAgent) -> "AgentPipeline":
        """Add an agent to the pipeline."""
        self.agents.append(agent)
        return self
    
    async def execute(self, initial_input: Any) -> AgentResult:
        """
        Execute all agents in sequence.
        
        Args:
            initial_input: Input for the first agent
            
        Returns:
            Final agent result or first failure
        """
        self.logger.task_start(f"Executing pipeline with {len(self.agents)} agents")
        
        current_input = initial_input
        total_metrics = AgentMetrics()
        total_metrics.start_time = time.time()
        
        for i, agent in enumerate(self.agents):
            self.logger.info(f"Executing agent {i+1}/{len(self.agents)}: {agent.name}")
            
            result = await agent.execute(current_input)
            
            if not result.success:
                total_metrics.end_time = time.time()
                self.logger.task_failed(
                    f"Pipeline {self.name}",
                    error=f"Agent {agent.name} failed: {result.error}"
                )
                return AgentResult.fail(
                    f"Pipeline failed at {agent.name}: {result.error}",
                    total_metrics
                )
            
            # Output becomes next input
            current_input = result.data
            
            # Aggregate metrics
            total_metrics.items_processed += result.metrics.items_processed
            total_metrics.items_failed += result.metrics.items_failed
            total_metrics.bytes_processed += result.metrics.bytes_processed
        
        total_metrics.end_time = time.time()
        self.logger.task_complete(
            f"Pipeline {self.name}",
            duration_ms=total_metrics.duration_ms,
            items_processed=total_metrics.items_processed,
        )
        
        return AgentResult.ok(current_input, total_metrics)
