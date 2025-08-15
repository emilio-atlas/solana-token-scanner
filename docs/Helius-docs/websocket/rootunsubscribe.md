# rootUnsubscribe

Unsubscribe from root notifications.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| subscriptionId | number | Yes | Subscription ID to cancel (returned from rootSubscribe) |

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "rootUnsubscribe",
  "params": [0]
}
```

## Response

```json
{
  "jsonrpc": "2.0",
  "result": true,
  "id": 1
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| result | boolean | `true` if unsubscribe succeeded, `false` otherwise |

## Related Methods

- [rootSubscribe](./rootsubscribe.md) - Subscribe to root notifications
