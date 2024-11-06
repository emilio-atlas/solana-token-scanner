"""
Telegram bot entry point.

Initializes all services and registers handlers.

Run the bot with ONE of:
  python scripts/run_bot.py
  python -m bot.main
Do not run both (e.g. two terminals or two run configs) or you will get two processes.
"""

import logging
import os
import sys
from pathlib import Path

from telegram import BotCommand
from telegram.ext import (
    Application, 
    CommandHandler, 
    MessageHandler, 
    CallbackQueryHandler, 
    filters,
)

from app.config import get_settings
from app.database.connection import DatabasePool
from app.cache.redis import CacheClient
from app.providers.birdeye import BirdeyeProvider
from app.providers.helius import HeliusProvider
from app.scoring.heuristics import HeuristicManager
from app.scoring.engine import ScoringEngine
from app.services.scan import ScanService
from app.services.user import UserService
from app.services.smart_money import SmartMoneyService
from app.services.forensics import ForensicsService
from app.services.trending import TrendingService
from app.services.wallet_forensics import WalletForensicsService
from app.services.group_tracker import GroupTrackerService
from app.services.group import GroupService
from app.services.wallet_manager import WalletManager
from app.services.trading_settings import TradingSettingsService
from app.services.trading import TradingService

from bot.handlers.start import start_handler, menu_handler, start_menu_callback_handler
from bot.handlers.scan import scan_command_handler, card_command_handler, address_message_handler
from bot.handlers.callbacks import callback_handler
from bot.handlers.admin import admin_reload_handler, admin_stats_handler
from bot.handlers.trending import trending_handler, trending_callback
from bot.handlers.wallet import wallet_handler
from bot.handlers.settings import settings_handler, settings_callback_handler
from bot.handlers.trading import (
    trading_callback_handler,
    trading_menu_callback_handler,
    pnl_command_handler,
    linkwallet_command_handler,
    createwallet_command_handler,
    importwallet_command_handler,
    wallets_command_handler,
    verifywallet_command_handler,
)
from bot.handlers.trading_settings import trading_settings_callback_handler
from bot.handlers.group import (
    group_chat_created_handler,
    left_chat_member_handler,
    new_chat_members_handler,
    group_message_handler,
)

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def _process_exists(pid: int) -> bool:
    """Return True if a process with the given PID exists."""
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class ScannerBot:
    """
    Main bot class that manages all services and the Telegram application.
    """

    def __init__(self):
        self.settings = get_settings()
        
        # Services (initialized in setup)
        self.db_pool: DatabasePool | None = None
        self.cache: CacheClient | None = None
        self.provider: BirdeyeProvider | None = None
        self.helius: HeliusProvider | None = None
        self.forensics: ForensicsService | None = None
        self.heuristics: HeuristicManager | None = None
        self.scoring: ScoringEngine | None = None
        self.smart_money: SmartMoneyService | None = None
        self.scan_service: ScanService | None = None
        self.user_service: UserService | None = None
        self.trending_service: TrendingService | None = None
        self.wallet_service: WalletForensicsService | None = None
        self.group_tracker: GroupTrackerService | None = None
        self.group_service: GroupService | None = None
        self.wallet_manager: WalletManager | None = None
        self.trading_settings: TradingSettingsService | None = None
        self.trading_service: TradingService | None = None
        
        # Telegram application
        self.app: Application | None = None

    async def setup(self) -> None:
        """Initialize all services."""
        logger.info("Setting up services...")
        
        # Database
        self.db_pool = DatabasePool(self.settings.database_url)
        await self.db_pool.connect()
        
        # Cache
        self.cache = CacheClient(self.settings.redis_url)
        try:
            await self.cache.connect()
            # Clear scan cache on startup to ensure fresh data after restart
            logger.info("Clearing scan cache on startup for fresh data...")
            deleted = await self.cache.flush_pattern("scan:*")
            if deleted > 0:
                logger.info(f"Cleared {deleted} cached scan results")
            # Also clear rate limit cache
            rate_deleted = await self.cache.flush_pattern("rate:*")
            if rate_deleted > 0:
                logger.info(f"Cleared {rate_deleted} rate limit entries")
        except Exception as e:
            logger.warning(f"Redis connection failed, running without cache: {e}")
            self.cache = None
        
        # Provider
        self.provider = BirdeyeProvider(self.settings.birdeye_api_key)
        
        # Helius provider (for forensics - optional)
        if self.settings.helius_api_key:
            logger.info("Helius API key found, initializing forensics...")
            self.helius = HeliusProvider(api_key=self.settings.helius_api_key)
            self.forensics = ForensicsService(helius=self.helius, birdeye=self.provider)
            logger.info("Forensics service initialized (bundle/sniper detection enabled)")
        else:
            logger.warning("No Helius API key - forensics disabled (bundle/sniper data may be inaccurate)")
        
        # Heuristics
        self.heuristics = HeuristicManager(self.db_pool)
        await self.heuristics.load()
        
        # Scoring engine
        self.scoring = ScoringEngine(self.heuristics)
        
        # Smart money service
        self.smart_money = SmartMoneyService(provider=self.provider)
        
        # Trending service
        self.trending_service = TrendingService(db_pool=self.db_pool)
        
        # Wallet forensics service (requires Helius)
        self.wallet_service = None
        if self.helius:
            self.wallet_service = WalletForensicsService(
                helius=self.helius,
                birdeye=self.provider,
            )
            logger.info("Wallet forensics service initialized")
        else:
            logger.warning("No Helius API key - wallet forensics disabled")
        
        # Services
        self.scan_service = ScanService(
            provider=self.provider,
            scoring_engine=self.scoring,
            cache=self.cache,
            db_pool=self.db_pool,
            cooldown_seconds=self.settings.scan_cooldown_seconds,
            smart_money_service=self.smart_money,
            forensics_service=self.forensics,
            trending_service=self.trending_service,
        )
        
        self.user_service = UserService(self.db_pool)
        
        # Group tracker service
        self.group_tracker = GroupTrackerService(db_pool=self.db_pool)
        
        # Group service (settings, admins)
        self.group_service = GroupService(db_pool=self.db_pool)
        
        # Trading services
        if self.settings.trading_enabled:
            # Initialize wallet encryption
            crypto = None
            encryption_key = self.settings.wallet_encryption_key
            if encryption_key and encryption_key.strip():
                try:
                    from app.security.crypto import WalletCrypto
                    crypto = WalletCrypto(encryption_key.strip())
                    logger.info("✅ Wallet encryption initialized successfully")
                except Exception as e:
                    logger.error(f"❌ Failed to initialize wallet encryption: {e}", exc_info=True)
                    raise ValueError(f"Cannot initialize wallet encryption: {e}")
            else:
                logger.error(
                    "❌ WALLET_ENCRYPTION_KEY not set or empty - wallets CANNOT store private keys for automatic trading!\n"
                    "Set WALLET_ENCRYPTION_KEY in .env (or Railway environment variables) and restart the bot.\n"
                    "Generate a secure key with: python -c 'import secrets; print(secrets.token_urlsafe(32))'"
                )
            
            self.wallet_manager = WalletManager(db=self.db_pool, crypto=crypto)
            self.trading_settings = TradingSettingsService(db=self.db_pool)
            # Use Helius RPC if available, otherwise fallback to public RPC
            rpc_url = None
            if self.settings.helius_api_key:
                rpc_url = f"https://mainnet.helius-rpc.com/?api-key={self.settings.helius_api_key}"
            
            self.trading_service = TradingService(
                db=self.db_pool,
                wallet_manager=self.wallet_manager,
                settings_service=self.trading_settings,
                rpc_url=rpc_url,
            )
            logger.info("Trading services initialized")
        
        logger.info("All services initialized")

    async def shutdown(self) -> None:
        """Cleanup all services."""
        logger.info("Shutting down services...")
        
        if self.helius:
            await self.helius.close()
        
        if self.provider:
            await self.provider.close()
        
        if self.cache:
            await self.cache.disconnect()
        
        if self.db_pool:
            await self.db_pool.disconnect()
        
        logger.info("Shutdown complete")

    def register_handlers(self) -> None:
        """Register all command and message handlers."""
        if not self.app:
            raise RuntimeError("Application not initialized")
        
        # Store services in bot_data for handler access
        self.app.bot_data["scan_service"] = self.scan_service
        self.app.bot_data["user_service"] = self.user_service
        self.app.bot_data["trending_service"] = self.trending_service
        self.app.bot_data["wallet_service"] = self.wallet_service
        self.app.bot_data["group_tracker"] = self.group_tracker
        self.app.bot_data["group_service"] = self.group_service
        self.app.bot_data["helius"] = self.helius  # For address type detection
        self.app.bot_data["heuristics"] = self.heuristics
        self.app.bot_data["settings"] = self.settings
        self.app.bot_data["db_pool"] = self.db_pool
        if self.settings.trading_enabled:
            self.app.bot_data["wallet_manager"] = self.wallet_manager
            self.app.bot_data["trading_settings"] = self.trading_settings
            self.app.bot_data["trading_service"] = self.trading_service
        
        # Command handlers
        self.app.add_handler(CommandHandler("start", start_handler))
        self.app.add_handler(CommandHandler("menu", menu_handler))
        self.app.add_handler(CommandHandler("scan", scan_command_handler))
        self.app.add_handler(CommandHandler("card", card_command_handler))
        self.app.add_handler(CommandHandler("wallet", wallet_handler))
        self.app.add_handler(CommandHandler("trending", trending_handler))
        self.app.add_handler(CommandHandler("settings", settings_handler))
        if self.settings.trading_enabled:
            self.app.add_handler(CommandHandler("pnl", pnl_command_handler))
            self.app.add_handler(CommandHandler("linkwallet", linkwallet_command_handler))
            self.app.add_handler(CommandHandler("createwallet", createwallet_command_handler))
            self.app.add_handler(CommandHandler("importwallet", importwallet_command_handler))
            self.app.add_handler(CommandHandler("wallets", wallets_command_handler))
            self.app.add_handler(CommandHandler("verifywallet", verifywallet_command_handler))
        self.app.add_handler(CommandHandler("help", start_handler))  # Alias
        
        # Admin commands
        self.app.add_handler(CommandHandler("reload", admin_reload_handler))
        self.app.add_handler(CommandHandler("stats", admin_stats_handler))
        
        # Callback query handler (button presses)
        # IMPORTANT: Register more specific patterns first
        self.app.add_handler(CallbackQueryHandler(start_menu_callback_handler, pattern="^start:"))
        self.app.add_handler(CallbackQueryHandler(trending_callback, pattern="^trending:"))
        self.app.add_handler(CallbackQueryHandler(settings_callback_handler, pattern="^stg:"))
        if self.settings.trading_enabled:
            self.app.add_handler(CallbackQueryHandler(trading_settings_callback_handler, pattern="^trading:setting:"))  # Handle trading setting updates (most specific first)
            self.app.add_handler(CallbackQueryHandler(trading_menu_callback_handler, pattern="^menu:trading:"))
            # Wallet saved handler (wallet:saved:) - must come before wallet detail handler
            self.app.add_handler(CallbackQueryHandler(trading_callback_handler, pattern="^wallet:saved:"))  # Handle wallet:saved: callbacks
            # Wallet detail handler (wallet:view:, wallet:set_default:, etc.) - must come after wallet:saved:
            from bot.handlers.trading import wallet_detail_callback_handler
            self.app.add_handler(CallbackQueryHandler(wallet_detail_callback_handler, pattern="^wallet:"))
            self.app.add_handler(CallbackQueryHandler(trading_callback_handler, pattern="^trade:"))  # Handle trade: callbacks
        self.app.add_handler(CallbackQueryHandler(callback_handler))  # General handler (catches rest)
        
        # Pumpfun removed: run PumpfunPipeline repo separately if you need trend detection
        
        # Group event handlers
        self.app.add_handler(MessageHandler(
            filters.StatusUpdate.NEW_CHAT_MEMBERS,
            new_chat_members_handler
        ))
        self.app.add_handler(MessageHandler(
            filters.StatusUpdate.LEFT_CHAT_MEMBER,
            left_chat_member_handler
        ))
        self.app.add_handler(MessageHandler(
            filters.StatusUpdate.CHAT_CREATED,
            group_chat_created_handler
        ))
        
        # Address detection first: paste a contract address (no /scan) to scan immediately
        # Runs before quick-buy so pasted addresses always trigger a scan
        self.app.add_handler(MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            address_message_handler
        ), group=0)
        
        # Custom Quick Buy amount handler (only processes if pending_quick_buy exists)
        if self.settings.trading_enabled:
            from bot.handlers.quick_buy import custom_amount_handler
            self.app.add_handler(MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                custom_amount_handler
            ), group=0)
        
        # Group message tracking (runs in parallel, doesn't consume messages)
        # Track all text messages in groups
        # Set group=1 to run after address handler
        self.app.add_handler(MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            group_message_handler
        ), group=1)
        
        logger.info("Handlers registered")

    def _acquire_single_instance_lock(self) -> bool:
        """
        Ensure only one bot process runs. Uses a lock file with PID.
        Returns True if we got the lock, False if another instance is running.
        Lock file is in project root so both 'python scripts/run_bot.py' and
        'python -m bot.main' use the same path regardless of CWD.
        """
        project_root = Path(__file__).resolve().parent.parent
        lock_dir = Path(os.environ.get("BOT_LOCK_DIR", project_root))
        lock_file = lock_dir / ".kero_bot.lock"
        try:
            pid = os.getpid()
            if lock_file.exists():
                try:
                    existing = int(lock_file.read_text().strip())
                except (ValueError, OSError):
                    lock_file.unlink(missing_ok=True)
                else:
                    if existing != pid and _process_exists(existing):
                        logger.error(
                            "Another bot instance is already running (PID %s). "
                            "Stop it or use only one of: python scripts/run_bot.py OR python -m bot.main",
                            existing,
                        )
                        return False
            lock_file.write_text(str(pid))
            self._lock_file = lock_file
            return True
        except OSError as e:
            logger.warning("Could not create lock file: %s. Proceeding anyway.", e)
            return True

    def _release_single_instance_lock(self) -> None:
        """Release the single-instance lock file."""
        lock_file = getattr(self, "_lock_file", None)
        if lock_file and lock_file.exists():
            try:
                if lock_file.read_text().strip() == str(os.getpid()):
                    lock_file.unlink()
            except OSError:
                pass
            self._lock_file = None

    async def run(self) -> None:
        """Run the bot."""
        if not self._acquire_single_instance_lock():
            sys.exit(1)
        try:
            # Setup services
            await self.setup()
            
            # Create Telegram application
            self.app = Application.builder().token(
                self.settings.telegram_bot_token
            ).build()
            
            # Register handlers
            self.register_handlers()
            
            # Start the bot
            logger.info("Starting bot...")
            await self.app.initialize()
            await self.app.start()
            # Register command list so Telegram shows / menu
            commands = [
                BotCommand("start", "Start the bot"),
                BotCommand("menu", "Show menu"),
                BotCommand("scan", "Scan token by address"),
                BotCommand("wallet", "Scan wallet address"),
                BotCommand("trending", "Trending tokens"),
                BotCommand("settings", "Group settings (in groups)"),
                BotCommand("help", "Help"),
            ]
            if self.settings.trading_enabled:
                commands.append(BotCommand("pnl", "SPNL summary"))
            await self.app.bot.set_my_commands(commands)
            
            # Start polling with retry logic for conflicts
            max_retries = 5
            retry_delay = 10
            for attempt in range(max_retries):
                try:
                    await self.app.updater.start_polling(drop_pending_updates=True)
                    logger.info("Bot is running. Press Ctrl+C to stop.")
                    break
                except Exception as e:
                    if "Conflict" in str(e) or "409" in str(e):
                        if attempt < max_retries - 1:
                            logger.warning(
                                f"Conflict detected (another instance may be running). "
                                f"Retrying in {retry_delay} seconds... (attempt {attempt + 1}/{max_retries})"
                            )
                            await asyncio.sleep(retry_delay)
                            retry_delay *= 2  # Exponential backoff
                        else:
                            logger.error(
                                "Failed to start polling after multiple attempts. "
                                "Make sure only one bot instance is running."
                            )
                            raise
                    else:
                        raise
            
            # Keep running
            
            # Run forever until interrupted
            import asyncio
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                logger.info("Bot event loop cancelled")
            
        except KeyboardInterrupt:
            logger.info("Received shutdown signal")
        finally:
            self._release_single_instance_lock()
            # Cleanup
            if self.app:
                await self.app.updater.stop()
                await self.app.stop()
                await self.app.shutdown()
            await self.shutdown()


async def main():
    """Entry point."""
    # Fix Windows console encoding
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    
    bot = ScannerBot()
    await bot.run()


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
