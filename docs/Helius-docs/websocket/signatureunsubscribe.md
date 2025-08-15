# signatureUnsubscribe

Unsubscribe from signature confirmation notification.

> **Note:** `signatureSubscribe` automatically unsubscribes after sending the notification. This method is primarily used to cancel a subscription before the notification is received.

## Endpoints

| Network | Endpoint URL |
|---------|--------------|
| **Mainnet** | `wss://mainnet.helius-rpc.com/?api-key=YOUR_API_KEY` |
| **Devnet** | `wss://devnet.helius-rpc.com/?api-key=YOUR_API_KEY` |

## Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| subscriptionId | number | Yes | Subscription ID to cancel (returned from signatureSubscribe) |

## Request Example

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "signatureUnsubscribe",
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

- [signatureSubscribe](./signaturesubscribe.md) - Subscribe to signature notifications
