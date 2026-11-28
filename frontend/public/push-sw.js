/* HazardLens Web Push Service Worker Extension
 * Imported into Workbox SW via vite.config.js (`workbox.importScripts`)
 * and also usable standalone at `/push-sw.js`.
 */

self.addEventListener('push', (event) => {
  let payload = {}
  if (event.data) {
    try {
      payload = event.data.json()
    } catch {
      payload = { body: event.data.text() }
    }
  }

  const title = payload.title || 'HazardLens Live Alert'
  const body =
    payload.body ||
    'A new hazard alert has been dispatched. Tap to open Notification Center.'
  const severity = payload.severity || 'high'
  const targetUrl = payload.url || '/dashboard/notifications'

  const options = {
    body,
    icon: payload.icon || '/pwa-192x192.png',
    badge: payload.badge || '/pwa-192x192.png',
    tag: payload.tag || payload.alertId || 'hazardlens-live-alert',
    renotify: true,
    requireInteraction: severity === 'critical' || severity === 'high',
    vibrate: [200, 100, 200],
    data: {
      url: targetUrl,
      alertId: payload.alertId || null,
      phone: payload.phone || null,
      subscriptionId: payload.subscriptionId || null,
      severity,
      sentAt: payload.sentAt || new Date().toISOString(),
    },
  }

  event.waitUntil(
    (async () => {
      await self.registration.showNotification(title, options)
      const clientList = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      })
      for (const client of clientList) {
        client.postMessage({
          type: 'PUSH_RECEIVED',
          payload: {
            ...payload,
            title,
            body,
            severity,
            url: targetUrl,
          },
        })
      }
    })()
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const targetUrl = event.notification?.data?.url || '/dashboard/notifications'

  event.waitUntil(
    (async () => {
      const clientList = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      })
      for (const client of clientList) {
        if ('focus' in client) {
          await client.focus()
          if ('navigate' in client) {
            try {
              await client.navigate(targetUrl)
            } catch {
              // Ignore cross-origin or navigation errors on existing tab
            }
          }
          return
        }
      }
      if (self.clients.openWindow) {
        await self.clients.openWindow(targetUrl)
      }
    })()
  )
})

self.addEventListener('pushsubscriptionchange', (event) => {
  event.waitUntil(
    (async () => {
      const clientList = await self.clients.matchAll({
        type: 'window',
        includeUncontrolled: true,
      })
      for (const client of clientList) {
        client.postMessage({ type: 'PUSH_SUBSCRIPTION_CHANGED' })
      }
    })()
  )
})
