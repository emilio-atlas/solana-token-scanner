"""
Wallet management keyboards with full menu-driven interface.
"""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def get_wallet_list_keyboard(wallets: list[dict], has_private_key: bool = False) -> InlineKeyboardMarkup:
    """
    Keyboard for wallet list page.
    Each wallet gets a button to view details.
    """
    rows = []
    
    # Refresh button at the top
    rows.append([
        InlineKeyboardButton("🔄 Refresh Balances", callback_data="menu:trading:wallets:refresh"),
    ])
    
    # Add each wallet as a clickable button
    for wallet in wallets:
        addr = wallet["wallet_address"]
        short_addr = f"{addr[:8]}...{addr[-8:]}"
        label = wallet.get("label", "")
        is_default = wallet.get("is_default", False)
        
        # Button text: show label if available, otherwise short address
        if label:
            button_text = f"{'⭐ ' if is_default else ''}{label[:20]}"
        else:
            button_text = f"{'⭐ ' if is_default else ''}{short_addr}"
        
        rows.append([
            InlineKeyboardButton(
                button_text,
                callback_data=f"wallet:view:{wallet['id']}"
            )
        ])
    
    # Action buttons
    rows.append([
        InlineKeyboardButton("➕ Create Wallet", callback_data="menu:trading:create"),
        InlineKeyboardButton("📥 Import Wallet", callback_data="menu:trading:import"),
    ])
    
    rows.append([
        InlineKeyboardButton("⚙️ Settings", callback_data="menu:trading:settings"),
        InlineKeyboardButton("← Back", callback_data="menu:trading:back"),
    ])
    
    return InlineKeyboardMarkup(rows)


def get_wallet_detail_keyboard(wallet_id: int, is_default: bool, has_private_key: bool) -> InlineKeyboardMarkup:
    """
    Keyboard for individual wallet detail page.
    Shows actions available for this wallet.
    """
    rows = []
    
    # Set as default (if not already default)
    if not is_default:
        rows.append([
            InlineKeyboardButton("⭐ Set as Default", callback_data=f"wallet:set_default:{wallet_id}")
        ])
    
    # View transactions
    rows.append([
        InlineKeyboardButton("📊 View Transactions", callback_data=f"wallet:transactions:{wallet_id}")
    ])
    
    # Wallet actions
    action_row = []
    if has_private_key:
        action_row.append(InlineKeyboardButton("🔑 Export Private Key", callback_data=f"wallet:export_key:{wallet_id}"))
    
    action_row.append(InlineKeyboardButton("🗑️ Remove Wallet", callback_data=f"wallet:remove:{wallet_id}"))
    if action_row:
        rows.append(action_row)
    
    # Navigation
    rows.append([
        InlineKeyboardButton("← Back to Wallets", callback_data="menu:trading:wallets"),
        InlineKeyboardButton("🏠 Main Menu", callback_data="menu:trading:back"),
    ])
    
    return InlineKeyboardMarkup(rows)


def get_wallet_remove_confirm_keyboard(wallet_id: int) -> InlineKeyboardMarkup:
    """Confirmation keyboard for wallet removal."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Yes, Remove", callback_data=f"wallet:remove_confirm:{wallet_id}"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"wallet:view:{wallet_id}"),
        ]
    ])
