"""
Run both Telegram bot and API server together.

This allows the scanner bot to serve both Telegram bot functionality
and REST API endpoints for external integrations (like the landing page).
"""

import asyncio
import logging
import signal
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from api.main import create_app
from bot.main import ScannerBot

logger = logging.getLogger(__name__)

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)


class CombinedRunner:
    """Run bot and API together."""
    
    def __init__(self):
        self.bot: ScannerBot | None = None
        self.api_app: FastAPI | None = None
        self.api_server: uvicorn.Server | None = None
        self.shutdown_event = asyncio.Event()
    
    async def run_api(self):
        """Run FastAPI server."""
        try:
            import os
            # Use Railway's PORT if available, otherwise default to 8000
            port = int(os.environ.get("PORT", 8000))
            self.api_app = create_app()
            config = uvicorn.Config(
                app=self.api_app,
                host="0.0.0.0",
                port=port,
                log_level="info",
            )
            self.api_server = uvicorn.Server(config)
            logger.info(f"Starting API server on port {port}...")
            await self.api_server.serve()
        except Exception as e:
            logger.error(f"API server error: {e}", exc_info=True)
            raise
    
    async def run_bot(self):
        """Run Telegram bot."""
        try:
            self.bot = ScannerBot()
            
            # Setup bot
            if not self.bot._acquire_single_instance_lock():
                logger.error("Another bot instance is running")
                return
            
            try:
                await self.bot.setup()
                
                # Create Telegram application
                from telegram.ext import Application
                from telegram import BotCommand
                import asyncio as aio
                
                self.bot.app = Application.builder().token(
                    self.bot.settings.telegram_bot_token
                ).build()
                
                self.bot.register_handlers()
                
                logger.info("Starting bot...")
                await self.bot.app.initialize()
                await self.bot.app.start()
                
                # Register commands
                commands = [
                    BotCommand("start", "Start the bot"),
                    BotCommand("menu", "Show menu"),
                    BotCommand("scan", "Scan token by address"),
                    BotCommand("wallet", "Scan wallet address"),
                    BotCommand("trending", "Trending tokens"),
                    BotCommand("settings", "Group settings (in groups)"),
                    BotCommand("help", "Help"),
                ]
                if self.bot.settings.trading_enabled:
                    commands.append(BotCommand("pnl", "SPNL summary"))
                await self.bot.app.bot.set_my_commands(commands)
                
                # Start polling
                max_retries = 5
                retry_delay = 10
                for attempt in range(max_retries):
                    try:
                        await self.bot.app.updater.start_polling(drop_pending_updates=True)
                        logger.info("Bot is running")
                        break
                    except Exception as e:
                        if "Conflict" in str(e) or "409" in str(e):
                            if attempt < max_retries - 1:
                                logger.warning(f"Conflict detected. Retrying in {retry_delay}s...")
                                await aio.sleep(retry_delay)
                                retry_delay *= 2
                            else:
                                raise
                        else:
                            raise
                
                # Wait for shutdown signal
                await self.shutdown_event.wait()
                
            finally:
                self.bot._release_single_instance_lock()
                if self.bot.app:
                    await self.bot.app.updater.stop()
                    await self.bot.app.stop()
                    await self.bot.app.shutdown()
                await self.bot.shutdown()
                
        except Exception as e:
            logger.error(f"Bot error: {e}", exc_info=True)
            raise
    
    async def run(self):
        """Run both bot and API concurrently."""
        try:
            # Start bot in background task
            bot_task = asyncio.create_task(self.run_bot())
            # Start API (this will run until shutdown)
            api_task = asyncio.create_task(self.run_api())
            
            # Wait for either to complete (or fail)
            done, pending = await asyncio.wait(
                [bot_task, api_task],
                return_when=asyncio.FIRST_COMPLETED
            )
            
            # If one completes, cancel the other
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            
            # Check for exceptions
            for task in done:
                if task.exception():
                    raise task.exception()
                    
        except KeyboardInterrupt:
            logger.info("Shutting down...")
        finally:
            await self.shutdown()
    
    async def shutdown(self):
        """Clean shutdown."""
        logger.info("Shutting down services...")
        
        # Signal shutdown
        self.shutdown_event.set()
        
        if self.api_server:
            self.api_server.should_exit = True
        
        if self.bot and self.bot.app:
            try:
                await self.bot.app.updater.stop()
                await self.bot.app.stop()
                await self.bot.app.shutdown()
            except Exception as e:
                logger.warning(f"Error shutting down bot app: {e}")
        
        if self.bot:
            try:
                await self.bot.shutdown()
            except Exception as e:
                logger.warning(f"Error shutting down bot: {e}")
        
        logger.info("Shutdown complete")


async def main():
    """Main entry point."""
    runner = CombinedRunner()
    
    # Handle signals
    def signal_handler(sig, frame):
        logger.info("Received shutdown signal")
        runner.shutdown_event.set()
        if runner.api_server:
            runner.api_server.should_exit = True
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        await runner.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    # Fix Windows console encoding
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    
    asyncio.run(main())
