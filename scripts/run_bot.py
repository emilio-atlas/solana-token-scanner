"""
Run the Telegram bot.

Simple entry point for running the bot locally.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.main import main


if __name__ == "__main__":
    asyncio.run(main())
