# getBlock

Returns identity and transaction information about a confirmed block in the ledger.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getBlock" |
| params | array | Yes | Array containing slot number and optional config object |

### Params Array

1. **slot** (integer, required): Slot number as a u64 integer
2. **config** (object, optional): Configuration object containing:
   - `encoding` (string): Encoding for transaction data
   - `transactionDetails` (string): Level of transaction detail to return
   - `maxSupportedTransactionVersion` (number): Maximum transaction version to support
   - `rewards` (boolean): Whether to include rewards
   - `commitment` (string): Commitment level

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getBlock",
    "params": [430]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": {
    "blockhash": "DUCT8VSgk2BXkMhQfxKVYfikEZCQf4dZ4ioPdGdaVxMN",
    "previousBlockhash": "HA2fJgGqmQezCXJRVNZAWPbRMXCPjUyo7VjRF47JGdYs",
    "parentSlot": 429,
    "transactions": [
      {
        "meta": {},
        "transaction": {
          "message": {
            "accountKeys": ["..."],
            "header": {
              "numReadonlySignedAccounts": 0,
              "numReadonlyUnsignedAccounts": 1,
              "numRequiredSignatures": 1
            },
            "instructions": [...],
            "recentBlockhash": "..."
          },
          "signatures": ["..."]
        }
      }
    ],
    "blockTime": null,
    "blockHeight": null,
    "rewards": [
      {
        "pubkey": "...",
        "lamports": 123,
        "rewardType": "..."
      }
    ]
  }
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| blockhash | string | The block's hash |
| previousBlockhash | string | The hash of the previous block |
| parentSlot | number | The slot of the parent block |
| transactions | array | Array of transactions in the block |
| blockTime | number/null | Unix timestamp of when the block was produced |
| blockHeight | number/null | The block height |
| rewards | array | Array of reward objects |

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
- Returns null if block is not available
