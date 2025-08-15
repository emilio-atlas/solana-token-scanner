# getTokenAccountsByOwner

Returns all SPL Token accounts by token owner.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getTokenAccountsByOwner" |
| params | array | Yes | Array containing owner address, filter, and optional config |

### Params Array

1. **owner** (string, required): Solana wallet address (pubkey) of the account owner to query token holdings for, as a base-58 encoded string
2. **filter** (object, required): Filter object containing either:
   - `mint` (string): Token mint address to filter by, OR
   - `programId` (string): Token program ID (e.g., TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA)
3. **config** (object, optional): Configuration object containing:
   - `encoding` (string): Data encoding (jsonParsed, base58, base64)
   - `commitment` (string): Commitment level
   - `changedSinceSlot` (number): Returns only accounts modified at or after this slot

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getTokenAccountsByOwner",
    "params": [
      "A1TMhSGzQxMr1TboBKtgixKz1sS6REASMxPo1qsyTSJd",
      {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"},
      {"encoding": "jsonParsed"}
    ]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": {
    "context": {
      "apiVersion": "2.0.15",
      "slot": 341197933
    },
    "value": [
      {
        "pubkey": "BGocb4GEpbTFm8UFV2VsDSaBXHELPfAXrvd4vtt8QWrA",
        "account": {
          "lamports": 2039280,
          "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
          "data": {
            "program": "spl-token",
            "parsed": {
              "info": {
                "isNative": false,
                "mint": "2cHr7QS3xfuSV8wdxo3ztuF4xbiarF6Nrgx3qpx3HzXR",
                "owner": "A1TMhSGzQxMr1TboBKtgixKz1sS6REASMxPo1qsyTSJd",
                "state": "initialized",
                "tokenAmount": {
                  "amount": "420000000000000",
                  "decimals": 6,
                  "uiAmount": 420000000,
                  "uiAmountString": "420000000"
                }
              }
            },
            "space": 165
          },
          "executable": false,
          "rentEpoch": 18446744073709552000,
          "space": 165
        }
      }
    ]
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| context.apiVersion | string | The API version |
| context.slot | number | The slot at which data was fetched |
| value | array | Array of token account objects |
| value[].pubkey | string | Token account address |
| value[].account | object | Account data including lamports, owner, data |

### Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad Request |
| 401 | Unauthorized - Invalid API key |
| 429 | Rate limit exceeded |
| 500 | Internal Server Error |
| 503 | Service Unavailable |
| 504 | Gateway Timeout |

## New Feature

`getTokenAccountsByOwner` now supports the `changedSinceSlot` parameter for incremental updates. When specified, the method returns only token accounts that have been modified at or after the given slot number. This is ideal for tracking token balance changes and portfolio updates.

## Notes

- Requires a valid Helius API key
- Use jsonParsed encoding for human-readable token data
- For complete wallet holdings, consider using DAS API's getAssetsByOwner
