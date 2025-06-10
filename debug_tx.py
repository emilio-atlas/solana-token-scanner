"""Debug a specific Pump.fun Create transaction."""
import asyncio
import os
import base58
import base64
from dotenv import load_dotenv

load_dotenv()

PUMPFUN_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
CREATE_DISCRIMINATOR = bytes([24, 30, 200, 40, 5, 28, 7, 119])  # 181ec828051c0777 (legacy)
CREATE_V2_DISCRIMINATOR = bytes([214, 144, 76, 236, 95, 139, 49, 180])  # d6904cec5f8b31b4 (current)

CREATE_LOG_PATTERNS = [
    "Program log: Instruction: Create",
    "Program log: Instruction: CreateV2",
]

def is_pumpfun_create_log(logs):
    """Check if this is a real Pump.fun Create transaction."""
    in_pumpfun = False
    for log in logs:
        if f"Program {PUMPFUN_PROGRAM_ID} invoke" in log:
            in_pumpfun = True
        elif "success" in log and PUMPFUN_PROGRAM_ID in log:
            in_pumpfun = False
        
        if in_pumpfun:
            stripped = log.strip()
            for pattern in CREATE_LOG_PATTERNS:
                if stripped == pattern:
                    return True
    return False

def has_any_create_log(logs):
    """Check if there's any Create-related log (for debugging)."""
    for log in logs:
        if "Instruction: Create" in log and "CreateTokenAccount" not in log:
            return True
    return False

async def main():
    from app.providers.helius import HeliusProvider
    
    api_key = os.getenv("HELIUS_API_KEY")
    helius = HeliusProvider(api_key=api_key)
    
    print("Searching for a real Pump.fun Create transaction...")
    
    # Get recent signatures
    signatures = await helius.get_signatures_for_address(PUMPFUN_PROGRAM_ID, limit=200)
    print(f"Checking {len(signatures)} transactions...")
    
    # Find a Create transaction
    full_sig = None
    tx = None
    
    for i, s in enumerate(signatures):
        sig = s.get("signature", "")
        if i % 20 == 0:
            print(f"  Checked {i} transactions...")
        
        # Fetch and check logs
        test_tx = await helius.get_transaction(sig, encoding="jsonParsed")
        if not test_tx:
            continue
        
        logs = test_tx.get("meta", {}).get("logMessages", [])
        
        # First check for exact Pump.fun Create
        if is_pumpfun_create_log(logs):
            print(f"\n=== FOUND PUMP.FUN CREATE TRANSACTION ===")
            print(f"Signature: {sig}")
            full_sig = sig
            tx = test_tx
            break
        
        # Also check for any Create log (for debugging)
        if has_any_create_log(logs):
            create_logs = [l for l in logs if "Create" in l]
            print(f"\n  Found Create log in {sig[:20]}...: {create_logs[:2]}")
    
    if not tx:
        print("No Create transaction found in recent history")
        return
    
    print(f"Full signature: {full_sig}")
    
    # Fetch transaction
    tx = await helius.get_transaction(full_sig, encoding="jsonParsed")
    if not tx:
        print("Could not fetch transaction")
        return
    
    # Print logs
    logs = tx.get("meta", {}).get("logMessages", [])
    print(f"\n=== LOGS ({len(logs)}) ===")
    for log in logs:
        if "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P" in log or "Create" in log:
            print(f"  {log}")
    
    # Print instructions
    message = tx.get("transaction", {}).get("message", {})
    instructions = message.get("instructions", [])
    account_keys = message.get("accountKeys", [])
    
    # Handle dict account keys
    if account_keys and isinstance(account_keys[0], dict):
        account_keys = [ak.get("pubkey", ak) for ak in account_keys]
    
    print(f"\n=== INSTRUCTIONS ({len(instructions)}) ===")
    
    for i, ix in enumerate(instructions):
        program_id_index = ix.get("programIdIndex", -1)
        program_id = ix.get("programId")
        if not program_id and program_id_index >= 0 and program_id_index < len(account_keys):
            program_id = account_keys[program_id_index]
        
        if program_id != PUMPFUN_PROGRAM_ID:
            continue
        
        print(f"\n  [{i}] PUMP.FUN INSTRUCTION")
        data = ix.get("data", "")
        accounts = ix.get("accounts", [])
        
        print(f"      Data: {data[:60]}...")
        print(f"      Accounts: {len(accounts)}")
        
        # Try decoding
        try:
            # Try base58
            decoded = base58.b58decode(data)
            print(f"      Decoded (base58): {decoded[:20].hex()}...")
            print(f"      Discriminator: {decoded[:8].hex()}")
            print(f"      Expected Create:   {CREATE_DISCRIMINATOR.hex()}")
            print(f"      Expected CreateV2: {CREATE_V2_DISCRIMINATOR.hex()}")
            print(f"      Match: {decoded[:8] in (CREATE_DISCRIMINATOR, CREATE_V2_DISCRIMINATOR)}")
        except Exception as e:
            print(f"      Base58 decode failed: {e}")
        
        try:
            # Try base64
            padded = data
            missing = len(data) % 4
            if missing:
                padded = data + '=' * (4 - missing)
            decoded = base64.b64decode(padded)
            print(f"      Decoded (base64): {decoded[:20].hex()}...")
            print(f"      Discriminator: {decoded[:8].hex()}")
            print(f"      Match: {decoded[:8] == CREATE_DISCRIMINATOR}")
        except Exception as e:
            print(f"      Base64 decode failed: {e}")
    
    # Check inner instructions
    inner_instructions = tx.get("meta", {}).get("innerInstructions", [])
    print(f"\n=== INNER INSTRUCTIONS ({len(inner_instructions)} groups) ===")
    
    for group in inner_instructions:
        for ix in group.get("instructions", []):
            program_id = ix.get("programId", "")
            if program_id != PUMPFUN_PROGRAM_ID:
                continue
            
            print(f"\n  Inner Pump.fun instruction:")
            data = ix.get("data", "")
            print(f"      Data: {data[:60]}...")
            
            try:
                decoded = base58.b58decode(data)
                print(f"      Discriminator: {decoded[:8].hex()}")
                print(f"      Expected:      {CREATE_DISCRIMINATOR.hex()}")
                print(f"      Match: {decoded[:8] == CREATE_DISCRIMINATOR}")
            except Exception as e:
                print(f"      Decode failed: {e}")

if __name__ == "__main__":
    asyncio.run(main())
