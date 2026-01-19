"""Main entry point."""
import os
from dotenv import load_dotenv

load_dotenv()

def main():
    print(f"Project: {os.getenv('PROJECT_NAME', 'unnamed')}")

if __name__ == "__main__":
    main()
