# getProgramAccounts

Returns all accounts owned by the provided program Pubkey.

## Endpoint

**POST** `https://mainnet.helius-rpc.com/?api-key=<api-key>`

**POST** `https://devnet.helius-rpc.com/?api-key=<api-key>`

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| jsonrpc | string | Yes | The JSON-RPC protocol version. Must be "2.0" |
| id | string | Yes | A unique identifier for the request |
| method | string | Yes | The RPC method name: "getProgramAccounts" |
| params | array | Yes | Array containing program pubkey and optional config object |

### Params Array

1. **programId** (string, required): The Solana program public key (address) to query accounts for, as a base-58 encoded string
2. **config** (object, optional): Configuration object containing:
   - `encoding` (string): Encoding format for account data
   - `commitment` (string): Commitment level
   - `filters` (array): Filter results using various filter objects
   - `withContext` (boolean): Wrap the result in a context object
   - `changedSinceSlot` (number): Returns only accounts modified at or after this slot

## Request Example

```bash
curl --request POST \
  --url 'https://mainnet.helius-rpc.com/?api-key=<api-key>' \
  --header 'Content-Type: application/json' \
  --data '{
    "jsonrpc": "2.0",
    "id": "1",
    "method": "getProgramAccounts",
    "params": [
      "4Nd1mBQtrMJVYVfKf2PJy9NZUZdTAsp7D4xWLs4gDB4T"
    ]
  }'
```

## Response

### Success Response (200)

```json
{
  "jsonrpc": "2.0",
  "id": "1",
  "result": [
    {
      "pubkey": "CxELquR1gPP8wHe33gZ4QxqGB3sZ9RSwsJ2KshVewkFY",
      "account": {
        "lamports": 15298080,
        "owner": "4Nd1mBQtrMJVYVfKf2PJy9NZUZdTAsp7D4xWLs4gDB4T",
        "data": ["2R9jLfiAQ9bgdcw6h8s44439", "base58"],
        "executable": false,
        "rentEpoch": 28,
        "space": 42
      }
    }
  ]
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| pubkey | string | The account's public key |
| account.lamports | number | Number of lamports assigned to this account |
| account.owner | string | Base-58 encoded pubkey of the program this account is assigned to |
| account.data | array | Data associated with the account |
| account.executable | boolean | Whether the account contains a program |
| account.rentEpoch | number | The epoch at which this account will next owe rent |
| account.space | number | The data size of the account |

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

`getProgramAccounts` now supports the `changedSinceSlot` parameter for incremental updates. When specified, the method returns only accounts that have been modified at or after the given slot number. This is perfect for real-time indexing and data synchronization workflows.

## Notes

- Requires a valid Helius API key
- This can be a computationally expensive call
- Consider using filters to reduce the result set
- Results may be paginated for large programs
