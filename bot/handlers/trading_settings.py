"""
Trading settings callback handler for interactive settings updates.
"""

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)


async def _refresh_settings_view(update: Update, context: ContextTypes.DEFAULT_TYPE, db_user, trading_settings, wallet_manager):
    """Refresh the settings view with current values."""
    query = update.callback_query
    if not query or not query.message:
        return
    
    # Get current settings
    settings = await trading_settings.get_settings(db_user.id)
    default_amount = settings.get("default_buy_amount", 0.5)
    slippage = settings.get("slippage_tolerance", 1.0)
    quick_buy_groups = settings.get("quick_buy_enabled_in_groups", True)
    priority = settings.get("transaction_priority", "medium")
    max_price_impact = settings.get("max_price_impact_percent", 5.0)
    max_slippage = settings.get("max_slippage_percent", 5.0)
    
    # Get default wallet
    default_wallet = await wallet_manager.get_default_wallet(db_user.id) if wallet_manager else None
    wallet_display = "None"
    if default_wallet:
        addr = default_wallet["wallet_address"]
        wallet_display = f"{addr[:8]}...{addr[-8:]}"
    
    # Get all wallets for selection
    all_wallets = await wallet_manager.get_user_wallets(db_user.id) if wallet_manager else []
    
    priority_display = {
        "low": "Low",
        "medium": "Medium",
        "high": "High",
        "very_high": "Very High"
    }.get(priority, "Medium")
    
    # Clear status display for Quick Buy in Groups
    groups_status = "✅ <b>ENABLED</b>" if quick_buy_groups else "❌ <b>DISABLED</b>"
    
    text = (
        "⚙️ <b>Trading Settings</b>\n\n"
        f"💰 <b>Default Buy Amount:</b> {default_amount} SOL\n"
        f"📊 <b>Slippage Tolerance:</b> {slippage}%\n"
        f"⚡ <b>Transaction Priority:</b> {priority_display}\n"
        f"📉 <b>Max Price Impact:</b> {max_price_impact}%\n"
        f"🛡️ <b>Max Slippage:</b> {max_slippage}%\n"
        f"👛 <b>Default Wallet:</b> <code>{wallet_display}</code>\n"
        f"👥 <b>Quick Buy in Groups:</b> {groups_status}\n\n"
        "<b>Configure:</b>"
    )
    
    # Create settings keyboard
    keyboard_rows = []
    
    # Quick Buy in Groups toggle - clearer: show current state + action
    if quick_buy_groups:
        # Currently ENABLED - button will DISABLE it
        toggle_text = "🔄 Turn OFF Quick Buy in Groups"
    else:
        # Currently DISABLED - button will ENABLE it
        toggle_text = "🔄 Turn ON Quick Buy in Groups"
    
    keyboard_rows.append([
        InlineKeyboardButton(
            toggle_text,
            callback_data=f"trading:setting:toggle_groups:{not quick_buy_groups}"
        )
    ])
    
    # Default buy amount buttons (more options including smaller amounts)
    keyboard_rows.append([
        InlineKeyboardButton("💰 0.01 SOL", callback_data="trading:setting:amount:0.01"),
        InlineKeyboardButton("💰 0.05 SOL", callback_data="trading:setting:amount:0.05"),
        InlineKeyboardButton("💰 0.1 SOL", callback_data="trading:setting:amount:0.1"),
    ])
    keyboard_rows.append([
        InlineKeyboardButton("💰 0.5 SOL", callback_data="trading:setting:amount:0.5"),
        InlineKeyboardButton("💰 1.0 SOL", callback_data="trading:setting:amount:1.0"),
        InlineKeyboardButton("💰 Custom", callback_data="trading:setting:amount:custom"),
    ])
    
    # Slippage buttons
    keyboard_rows.append([
        InlineKeyboardButton("📊 1%", callback_data="trading:setting:slippage:1.0"),
        InlineKeyboardButton("📊 3%", callback_data="trading:setting:slippage:3.0"),
        InlineKeyboardButton("📊 5%", callback_data="trading:setting:slippage:5.0"),
    ])
    
    # Transaction Priority buttons
    keyboard_rows.append([
        InlineKeyboardButton("⚡ Low", callback_data="trading:setting:priority:low"),
        InlineKeyboardButton("⚡ Medium", callback_data="trading:setting:priority:medium"),
        InlineKeyboardButton("⚡ High", callback_data="trading:setting:priority:high"),
    ])
    
    # Max Price Impact buttons
    keyboard_rows.append([
        InlineKeyboardButton("📉 Max Impact 3%", callback_data="trading:setting:max_impact:3.0"),
        InlineKeyboardButton("📉 Max Impact 5%", callback_data="trading:setting:max_impact:5.0"),
        InlineKeyboardButton("📉 Max Impact 10%", callback_data="trading:setting:max_impact:10.0"),
    ])
    
    # Default wallet selection (if user has wallets)
    if all_wallets:
        keyboard_rows.append([
            InlineKeyboardButton("👛 Select Default Wallet", callback_data="trading:setting:select_wallet"),
        ])
    
    keyboard_rows.append([
        InlineKeyboardButton("← Back", callback_data="menu:trading:back"),
    ])
    
    keyboard = InlineKeyboardMarkup(keyboard_rows)
    
    await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)


async def trading_settings_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle trading settings updates: trading:setting:TYPE:VALUE
    """
    query = update.callback_query
    if not query or not query.data:
        return
    
    if not query.data.startswith("trading:setting:"):
        return
    
    # Parse: trading:setting:TYPE:VALUE
    parts = query.data.split(":", 3)
    if len(parts) < 4:
        await query.answer("Invalid setting.", show_alert=True)
        return
    
    _, _, setting_type, setting_value = parts
    
    user_service = context.bot_data.get("user_service")
    trading_settings = context.bot_data.get("trading_settings")
    wallet_manager = context.bot_data.get("wallet_manager")
    
    if not user_service or not trading_settings:
        await query.answer("Services not initialized.", show_alert=True)
        return
    
    user = update.effective_user
    if not user:
        await query.answer("User not found.", show_alert=True)
        return
    
    try:
        db_user = await user_service.get_by_telegram_id(user.id)
        if not db_user:
            db_user = await user_service.get_or_create(telegram_id=user.id, username=user.username)
        
        if setting_type == "toggle_groups":
            enabled = setting_value.lower() == "true"
            await trading_settings.update_quick_buy_in_groups(db_user.id, enabled)
            status_text = "✅ ENABLED" if enabled else "❌ DISABLED"
            await query.answer(f"Quick Buy in Groups: {status_text}", show_alert=False)
            # Refresh settings view - manually rebuild it
            await _refresh_settings_view(update, context, db_user, trading_settings, wallet_manager)
            return
        
        elif setting_type == "amount":
            if setting_value == "custom":
                # Ask user to input custom amount
                await query.answer("💰 Enter custom amount", show_alert=False)
                text = (
                    "💰 <b>Custom Default Buy Amount</b>\n\n"
                    "Enter the default amount of SOL you want to use for Quick Buy:\n\n"
                    "<b>Examples:</b>\n"
                    "• <code>0.01</code> for 0.01 SOL\n"
                    "• <code>0.1</code> for 0.1 SOL\n"
                    "• <code>1.5</code> for 1.5 SOL\n\n"
                    "Send a message with just the number (e.g., <code>0.01</code>)"
                )
                
                # Store pending custom amount setting
                context.user_data["pending_custom_amount"] = True
                
                await query.edit_message_text(text, parse_mode="HTML")
                return
            
            try:
                amount = float(setting_value)
                if amount <= 0:
                    await query.answer("❌ Amount must be greater than 0", show_alert=True)
                    return
                if amount > 100:
                    await query.answer("❌ Maximum amount is 100 SOL", show_alert=True)
                    return
                
                await trading_settings.update_default_buy_amount(db_user.id, amount)
                await query.answer(f"✅ Default buy amount: {amount} SOL", show_alert=False)
                # Refresh settings view
                await _refresh_settings_view(update, context, db_user, trading_settings, wallet_manager)
                return
            except ValueError:
                await query.answer("❌ Invalid amount format", show_alert=True)
                return
        
        elif setting_type == "slippage":
            slippage = float(setting_value)
            await trading_settings.update_slippage(db_user.id, slippage)
            await query.answer(f"✅ Slippage: {slippage}%", show_alert=False)
            # Refresh settings view
            await _refresh_settings_view(update, context, db_user, trading_settings, wallet_manager)
            return
        
        elif setting_type == "select_wallet":
            # Show wallet selection menu
            if not wallet_manager:
                await query.answer("Wallet manager not initialized.", show_alert=True)
                return
            
            wallets = await wallet_manager.get_user_wallets(db_user.id)
            if not wallets:
                await query.answer("No wallets found. Create one first.", show_alert=True)
                return
            
            # Create wallet selection keyboard
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            wallet_rows = []
            for wallet in wallets:
                addr = wallet["wallet_address"]
                short_addr = f"{addr[:8]}...{addr[-8:]}"
                label = wallet.get("label", "")
                is_default = wallet.get("is_default", False)
                default_badge = " ⭐" if is_default else ""
                button_text = f"{short_addr}{default_badge}"
                if label:
                    button_text = f"{label[:15]}...{default_badge}"
                
                wallet_rows.append([
                    InlineKeyboardButton(
                        button_text,
                        callback_data=f"trading:setting:wallet:{wallet['id']}"
                    )
                ])
            
            wallet_rows.append([
                InlineKeyboardButton("← Back to Settings", callback_data="menu:trading:settings"),
            ])
            
            wallet_keyboard = InlineKeyboardMarkup(wallet_rows)
            
            await query.edit_message_text(
                "👛 <b>Select Default Wallet</b>\n\n"
                "Choose which wallet to use for Quick Buy:",
                parse_mode="HTML",
                reply_markup=wallet_keyboard,
            )
            return
        
        elif setting_type == "wallet":
            wallet_id = int(setting_value)
            await trading_settings.update_default_wallet(db_user.id, wallet_id)
            # Also update wallet_manager default
            if wallet_manager:
                await wallet_manager.set_default_wallet(db_user.id, wallet_id)
            await query.answer("✅ Default wallet updated!", show_alert=False)
            # Go back to settings
            await _refresh_settings_view(update, context, db_user, trading_settings, wallet_manager)
            return
        
        elif setting_type == "priority":
            priority = setting_value.lower()
            if priority not in ("low", "medium", "high", "very_high"):
                await query.answer("Invalid priority level.", show_alert=True)
                return
            await trading_settings.update_transaction_priority(db_user.id, priority)
            await query.answer(f"✅ Transaction priority set to {priority.title()}!", show_alert=False)
            await _refresh_settings_view(update, context, db_user, trading_settings, wallet_manager)
            return
        
        elif setting_type == "max_impact":
            max_impact = float(setting_value)
            await trading_settings.update_max_price_impact(db_user.id, max_impact)
            await query.answer(f"✅ Max price impact set to {max_impact}%!", show_alert=False)
            await _refresh_settings_view(update, context, db_user, trading_settings, wallet_manager)
            return
        
    except Exception as e:
        logger.error(f"Error updating setting: {e}", exc_info=True)
        await query.answer(f"Error: {str(e)}", show_alert=True)
