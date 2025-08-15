# programSubscribe

Subscribe to a program to receive notifications when the lamports or data for an account owned by the given program changes.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

> **Note:** WebSockets have a 10-minute inactivity timer; implementing health checks and sending pings every minute is heavily recommended.

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| programId | string | Yes | Pubkey of the program_id, as base-58 encoded string |
| encoding | string | No | Encoding format for account data |
| commitment | string | No | Commitment level (finalized, confirmed, processed) |
| filters | array | No | Array of filter objects to apply |

### Encoding Options

| Value | Description |
|-------|-------------|
| `base58` | Slow, legacy encoding |
| `base64` | Standard binary encoding |
| `base64+zstd` | Compressed binary encoding |
| `jsonParsed` | Human-readable JSON (uses program-specific parsers) |

### Filter Types

| Filter | Description |
|--------|-------------|
| `{ dataSize: number }` | Filter by account data size |
| `{ memcmp: { offset: number, bytes: string } }` | Filter by data at specific offset |

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "programSubscribe",
  "params": [
    "11111111111111111111111111111111",
    {
      "encoding": "base64",
      "filters": [
        { "dataSize": 80 }
      ]
    }
  ]
}
```

## Response

### Subscription Confirmation

```json
{
  "jsonrpc": "2.0",
  "result": 24040,
  "id": 1
}
```

The `result` value is the subscription ID needed to unsubscribe.

### Notification (base58)

```json
{
  "jsonrpc": "2.0",
  "method": "programNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5208469
      },
      "value": {
        "pubkey": "H4vnBqifaSACnKa7acsxstsY1iV1bvJNxsCY7enrd1hq",
        "account": {
          "data": ["base58-encoded-data", "base58"],
          "executable": false,
          "lamports": 33594,
          "owner": "11111111111111111111111111111111",
          "rentEpoch": 636,
          "space": 80
        }
      }
    },
    "subscription": 24040
  }
}
```

### Notification (jsonParsed)

```json
{
  "jsonrpc": "2.0",
  "method": "programNotification",
  "params": {
    "result": {
      "context": {
        "slot": 5208469
      },
      "value": {
        "pubkey": "H4vnBqifaSACnKa7acsxstsY1iV1bvJNxsCY7enrd1hq",
        "account": {
          "data": {
            "program": "spl-token",
            "parsed": {
              "type": "account",
              "info": {
                "mint": "...",
                "owner": "...",
                "tokenAmount": { ... }
              }
            }
          },
          "executable": false,
          "lamports": 33594,
          "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
          "rentEpoch": 636
        }
      }
    },
    "subscription": 24040
  }
}
```

## JavaScript Example

```javascript
const ws = new WebSocket('wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY');

ws.on('open', () => {
  // Subscribe to Token Program accounts
  ws.send(JSON.stringify({
    jsonrpc: '2.0',
    id: 1,
    method: 'programSubscribe',
    params: [
      'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA',
      {
        encoding: 'jsonParsed',
        commitment: 'finalized',
        filters: [
          { dataSize: 165 } // Token account size
        ]
      }
    ]
  }));
});

ws.on('message', (data) => {
  const message = JSON.parse(data);
  if (message.method === 'programNotification') {
    const { pubkey, account } = message.params.result.value;
    console.log('Account updated:', pubkey);
    console.log('Data:', account.data);
  }
});
```

## Related Methods

- [programUnsubscribe](./programunsubscribe.md) - Unsubscribe from program notifications
