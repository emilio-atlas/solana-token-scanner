"""
Handler for custom Quick Buy amount input.
"""

import logging
import re
from telegram import Update
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)


async def custom_amount_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle custom amount input for Quick Buy or Settings.
    User sends a message like "0.01" and we execute the trade or update settings.
    """
    if not update.message or not update.message.text:
        return
    
    # Check if there's a pending Quick Buy
    pending = context.user_data.get("pending_quick_buy")
    pending_custom_amount = context.user_data.get("pending_custom_amount")
    
    if not pending and not pending_custom_amount:
        return  # Not a custom amount input, let other handlers process it
    
    # Parse amount from message
    text = update.message.text.strip()
    
    # Extract number (supports formats like "0.01", "0.01 SOL", "$0.01", etc.)
    amount_match = re.search(r'(\d+\.?\d*)', text)
    if not amount_match:
        await update.message.reply_text(
            "❌ <b>Invalid amount</b>\n\n"
            "Please send a number like <code>0.01</code> or <code>0.1</code>",
            parse_mode="HTML"
        )
        return
    
    try:
        amount_sol = float(amount_match.group(1))
        
        # Validate amount
        if amount_sol <= 0:
            await update.message.reply_text(
                "❌ <b>Amount must be greater than 0</b>",
                parse_mode="HTML"
            )
            return
        
        if amount_sol > 100:  # Safety limit
            await update.message.reply_text(
                "❌ <b>Maximum amount is 100 SOL</b>",
                parse_mode="HTML"
            )
            return
        
        # Handle custom amount for settings
        if pending_custom_amount:
            trading_settings = context.bot_data.get("trading_settings")
            user_service = context.bot_data.get("user_service")
            
            if trading_settings and user_service:
                user = update.effective_user
                if user:
                    db_user = await user_service.get_by_telegram_id(user.id)
                    if db_user:
                        await trading_settings.update_default_buy_amount(db_user.id, amount_sol)
                        del context.user_data["pending_custom_amount"]
                        await update.message.reply_text(
                            f"✅ <b>Default buy amount updated!</b>\n\n"
                            f"Your default Quick Buy amount is now <b>{amount_sol} SOL</b>",
                            parse_mode="HTML"
                        )
                        return
        
        # Handle Quick Buy trade
        if not pending:
            return
        
        # Clear pending state
        del context.user_data["pending_quick_buy"]
        
        # Get services
        user_service = context.bot_data.get("user_service")
        wallet_manager = context.bot_data.get("wallet_manager")
        trading_service = context.bot_data.get("trading_service")
        trading_settings = context.bot_data.get("trading_settings")
        
        if not all([user_service, wallet_manager, trading_service, trading_settings]):
            await update.message.reply_text("❌ Trading services not initialized.", parse_mode="HTML")
            return
        
        user = update.effective_user
        if not user:
            await update.message.reply_text("❌ User not found.", parse_mode="HTML")
            return
        
        db_user = await user_service.get_or_create(telegram_id=user.id, username=user.username)
        
        # Check wallet
        default_wallet = await wallet_manager.get_default_wallet(db_user.id)
        if not default_wallet:
            await update.message.reply_text(
                "❌ <b>No wallet linked</b>\n\n"
                "Please set up a wallet first using /createwallet or /importwallet",
                parse_mode="HTML"
            )
            return
        
        if not default_wallet.get("has_private_key"):
            await update.message.reply_text(
                "❌ <b>Wallet has no private key</b>\n\n"
                "Use /createwallet or /importwallet to add a wallet with private key for automatic trading.",
                parse_mode="HTML"
            )
            return
        
        # Execute trade
        await update.message.reply_text(
            f"⏳ <b>Executing trade...</b>\n\n"
            f"Amount: <b>{amount_sol} SOL</b>\n"
            f"Token: <code>{pending['address'][:8]}...</code>",
            parse_mode="HTML"
        )
        
        try:
            tx_result = await trading_service.execute_buy_transaction(
                user_id=db_user.id,
                token_address=pending["address"],
                amount_sol=amount_sol,
                chain=pending["chain"],
            )
            
            tx_hash = tx_result["tx_hash"]
            token_amount = tx_result["token_amount"]
            price_impact = tx_result.get("price_impact", 0)
            tx_short = f"{tx_hash[:8]}...{tx_hash[-8:]}" if len(tx_hash) > 16 else tx_hash
            solscan_url = f"https://solscan.io/tx/{tx_hash}"
            
            success_text = (
                f"✅ <b>Trade Executed!</b>\n\n"
                f"💰 <b>Amount:</b> {amount_sol} SOL\n"
                f"📈 <b>Tokens Received:</b> {token_amount:.6f}\n"
                f"⚠️ <b>Price Impact:</b> {price_impact:.2f}%\n\n"
                f"🔗 <b>Transaction:</b>\n"
                f"<code>{tx_short}</code>\n\n"
                f"<a href=\"{solscan_url}\">View on Solscan →</a>"
            )
            
            await update.message.reply_text(
                success_text,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
            
        except Exception as e:
            logger.error(f"Error executing custom amount trade: {e}", exc_info=True)
            error_msg = str(e)
            await update.message.reply_text(
                f"❌ <b>Transaction failed</b>\n\n{error_msg[:200]}",
                parse_mode="HTML"
            )
    
    except ValueError:
        await update.message.reply_text(
            "❌ <b>Invalid amount format</b>\n\n"
            "Please send a number like <code>0.01</code>",
            parse_mode="HTML"
        )
