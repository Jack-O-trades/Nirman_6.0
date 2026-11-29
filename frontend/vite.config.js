import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      devOptions: {
        enabled: true,
      },
      includeAssets: ['vite.svg', 'pwa-192x192.png', 'pwa-512x512.png', 'push-sw.js'],
      manifest: {
        name: 'HazardLens — Disaster Intelligence',
        short_name: 'HazardLens',
        description: 'Geospatial disaster intelligence and risk-aware evacuation decision support.',
        theme_color: '#0f172a',
        background_color: '#0f172a',
        display: 'standalone',
        scope: '/',
        start_url: '/',
        icons: [
          {
            src: 'pwa-192x192.png',
            sizes: '192x192',
            type: 'image/png',
          },
          {
            src: 'pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any maskable',
          },
        ],
      },
      workbox: {
        // Include Web Push event handlers inside the active Workbox service worker
        importScripts: ['/push-sw.js'],
        // Precache the App Shell (HTML, CSS, JS, static assets)


        cleanupOutdatedCaches: true,

        maximumFileSizeToCacheInBytes: 5 * 1024 * 1024,
        globPatterns: ['**/*.{js,css,html,ico,png,svg,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//],
        runtimeCaching: [
          {
            // Never silently serve cached live hazard/routing API responses
            urlPattern: ({ url }) => url.pathname.startsWith('/api/'),
            handler: 'NetworkOnly',
          },
          {
            // Cache MapTiler raster tiles for offline basemap rendering
            urlPattern: /^https:\/\/api\.maptiler\.com\/maps\/.*/i,
            handler: 'CacheFirst',
            options: {
              cacheName: 'hazardlens-map-tiles-v1',
              expiration: {
                maxEntries: 1500,
                maxAgeSeconds: 60 * 60 * 24 * 30,
              },
              cacheableResponse: {
                statuses: [0, 200],
              },
            },
          },
        ],
      },
    }),
  ],
  optimizeDeps: {
    exclude: ['maplibre-gl'],
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
})