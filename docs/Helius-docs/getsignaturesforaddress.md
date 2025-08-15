# getSignaturesForAddress

Returns signatures for confirmed transactions that include the given address in their accountKeys list. Returns signatures backwards in time from the provided signature or most recent confirmed block.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getSignaturesForAddress" |
| params | array | Yes | Array containing address and optional config |

### Params Array

1. **address** (string, required): Solana account address to retrieve transaction history for (wallet, token, program, NFT, etc.)
2. **config** (object, optional): Configuration object containing:
   - `limit` (number): Maximum number of signatures to return (default: 1000, max: 1000)
   - `before` (string): Start searching backwards from this signature
   - `until` (string): Search until this signature
   - `commitment` (string): Commitment level
   - `minContextSlot` (number): The minimum slot at which the request can be evaluated

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getSignaturesForAddress",
    "params": ["Vote111111111111111111111111111111111111111"]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": [
    {
      "signature": "5h6xBEauJ3PK6SWCZ1PGjBvj8vDdWG3KpwATGy1ARAXFSDwt8GFXM7W5Ncn16wmqokgpiKRLuS83KUxyZyv2sUYv",
      "slot": 114,
      "err": null,
      "memo": null,
      "blockTime": null,
      "confirmationStatus": "finalized"
    }
  ]
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| signature | string | Transaction signature as base-58 encoded string |
| slot | number | The slot that contains the block with the transaction |
| err | object/null | Error if transaction failed, null if succeeded |
| memo | string/null | Memo associated with the transaction |
| blockTime | number/null | Unix timestamp of when the transaction was processed |
| confirmationStatus | string | Transaction confirmation status |

### Error Codes

| Code | Description |
|------|-------------|
| 400 | Bad Request |
| 401 | Unauthorized - Invalid API key |
| 429 | Rate limit exceeded |
| 500 | Internal Server Error |
| 503 | Service Unavailable |
| 504 | Gateway Timeout |

## Notes

- Requires a valid Helius API key
- Returns signatures in reverse chronological order
- Use `before` and `until` for pagination
- Consider using `getTransactionsForAddress` for more comprehensive transaction history
