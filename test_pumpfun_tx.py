"""Quick test to inspect Pump.fun transaction format."""
import asyncio
import json
import os
from dotenv import load_dotenv

load_dotenv()

async def main():
    from app.providers.helius import HeliusProvider
    
    api_key = os.getenv("HELIUS_API_KEY")
    if not api_key:
        print("No HELIUS_API_KEY found")
        return
    
    helius = HeliusProvider(api_key=api_key)
    
    # Get recent Pump.fun transactions
    print("Fetching recent Pump.fun transactions...")
    
    signatures = await helius.get_signatures_for_address(
        "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
        limit=50  # Check more transactions to find a Create
    )
    
    if not signatures:
        print("No signatures found")
        return
    
    print(f"Found {len(signatures)} signatures")
    
    # Find a Create transaction by fetching and checking logs
    for sig in signatures[:30]:  # Check first 30
        sig_str = sig.get("signature", "")
        print(f"\n--- Checking {sig_str[:16]}... ---")
        
        # Fetch with jsonParsed
        tx_parsed = await helius.get_transaction(sig_str, encoding="jsonParsed")
        
        if not tx_parsed:
            print("  Could not fetch transaction")
            continue
        
        logs = tx_parsed.get("meta", {}).get("logMessages", [])
        
        # Check if it's a Create - need to verify it's from Pump.fun, not Jupiter
        PUMPFUN_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
        in_pumpfun = False
        is_create = False
        
        for log in logs:
            if f"Program {PUMPFUN_PROGRAM_ID} invoke" in log:
                in_pumpfun = True
            elif "success" in log and PUMPFUN_PROGRAM_ID in log:
                in_pumpfun = False
            
            if in_pumpfun and log.strip() == "Program log: Instruction: Create":
                is_create = True
                break
        
        print(f"  Is Pump.fun Create: {is_create}")
        
        if not is_create:
            continue
        
        print("\n  === FOUND CREATE TRANSACTION ===")
        
        # Print the logs to see what data is available
        print("\n  LOGS:")
        for log in logs:
            print(f"    {log}")
        
        # Print instruction info
        message = tx_parsed.get("transaction", {}).get("message", {})
        instructions = message.get("instructions", [])
        account_keys = message.get("accountKeys", [])
        
        print(f"\n  Instructions: {len(instructions)}")
        print(f"  Account Keys: {len(account_keys)}")
        
        # Print first few account keys
        print("\n  First 10 Account Keys:")
        for i, key in enumerate(account_keys[:10]):
            if isinstance(key, dict):
                key = key.get("pubkey", key)
            print(f"    [{i}] {key}")
        
        # Print each instruction
        print("\n  Instructions:")
        for i, ix in enumerate(instructions):
            program_idx = ix.get("programIdIndex", -1)
            program_id = None
            if program_idx >= 0 and program_idx < len(account_keys):
                pk = account_keys[program_idx]
                program_id = pk.get("pubkey", pk) if isinstance(pk, dict) else pk
            
            # Also check for direct programId (inner instruction style)
            if not program_id:
                program_id = ix.get("programId", "unknown")
            
            data = ix.get("data", "")
            accounts = ix.get("accounts", [])
            
            print(f"\n    [{i}] Program: {program_id}")
            print(f"        Data (first 50): {data[:50]}..." if len(data) > 50 else f"        Data: {data}")
            print(f"        Accounts: {len(accounts)}")
            
            # If this is the Pump.fun program, decode the data
            if program_id == "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P":
                print("        >>> THIS IS PUMP.FUN")
                
                # Try to decode
                import base58
                import base64
                
                try:
                    # Try base58 first
                    decoded = base58.b58decode(data)
                    print(f"        Decoded (base58): {decoded[:20].hex()}...")
                    print(f"        Discriminator: {decoded[:8].hex()}")
                except:
                    pass
                
                try:
                    # Try base64
                    padded = data
                    missing = len(data) % 4
                    if missing:
                        padded = data + '=' * (4 - missing)
                    decoded = base64.b64decode(padded)
                    print(f"        Decoded (base64): {decoded[:20].hex()}...")
                    print(f"        Discriminator: {decoded[:8].hex()}")
                except Exception as e:
                    print(f"        Base64 decode failed: {e}")
        
        # Also check inner instructions
        inner_instructions = tx_parsed.get("meta", {}).get("innerInstructions", [])
        print(f"\n  Inner Instruction Groups: {len(inner_instructions)}")
        
        for group in inner_instructions[:2]:  # First 2 groups
            print(f"\n    Group index: {group.get('index')}")
            for ix in group.get("instructions", [])[:3]:  # First 3 per group
                program_id = ix.get("programId", "")
                data = ix.get("data", "")
                print(f"      Program: {program_id}")
                print(f"      Data (first 30): {data[:30]}..." if len(data) > 30 else f"      Data: {data}")
                
                if program_id == "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P":
                    print("      >>> THIS IS PUMP.FUN")
                    import base58
                    try:
                        decoded = base58.b58decode(data)
                        print(f"      Discriminator: {decoded[:8].hex()}")
                    except:
                        pass
        
        break  # Only analyze first Create transaction

if __name__ == "__main__":
    asyncio.run(main())
