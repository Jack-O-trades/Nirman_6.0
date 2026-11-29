import { PMTiles } from 'pmtiles'
import { offlineDb } from '@/lib/offlineDb'

export const PMTILES_CACHE_NAME = 'hazardlens-pmtiles-v1'
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:3001'
const STALE_THRESHOLD_HOURS = 24
const activeDownloads = new Set()

/**
 * Custom PMTiles Source that reads byte ranges directly from a locally cached
 * Blob in the browser's Cache API — works 100% offline without Range-request servers.
 */
class CacheApiPMTilesSource {
    constructor(cacheKey, blob) {
        this.cacheKey = cacheKey
        this.blob = blob
    }

    getKey() {
        return this.cacheKey
    }

    async getBytes(offset, length) {
        const slice = this.blob.slice(offset, offset + length)
        const buffer = await slice.arrayBuffer()
        return { data: buffer }
    }
}

/**
 * Evaluate freshness of a downloaded regional package.
 */
export function getPackageFreshness(lastUpdatedAt) {
    if (!lastUpdatedAt) {
        return { isStale: true, ageHours: null, label: 'UNKNOWN AGE' }
    }
    const ageMs = Date.now() - new Date(lastUpdatedAt).getTime()
    const ageHours = Math.max(0, Math.floor(ageMs / (1000 * 60 * 60)))
    const isStale = ageHours >= STALE_THRESHOLD_HOURS

    const label =
        ageHours < 1
            ? 'Updated < 1h ago'
            : ageHours < 24
                ? `Updated ${ageHours}h ago`
                : `STALE (${Math.floor(ageHours / 24)}d old)`

    return { isStale, ageHours, label }
}

/**
 * Download a Block-level (+ safety margin) regional package and persist it locally.
 * Stores PMTiles v3 in Cache Storage and roads/hazards/shelters in IndexedDB (Dexie).
 */
export async function downloadRegionalPackage(manifest, onProgress = () => { }) {
    const {
        regionId,
        name,
        version,
        bbox,
        pmtilesUrl,
        roadsUrl,
        hazardsUrl,
        sheltersUrl,
    } = manifest

    if (activeDownloads.has(regionId)) {
        throw new Error('Download already in progress for this region.')
    }
    activeDownloads.add(regionId)

    const cacheKey = `/offline-pmtiles/${regionId}.pmtiles`

    await offlineDb.regionalPackages.put({
        regionId,
        name,
        version,
        bbox,
        status: 'downloading',
        lastUpdatedAt: null,
        sizeBytes: 0,
    })

    try {
        onProgress(10, 'Downloading offline map tiles (PMTiles)...')
        const tilesRes = await fetch(pmtilesUrl)
        if (!tilesRes.ok) throw new Error(`PMTiles fetch failed (${tilesRes.status})`)
        const tilesBlob = await tilesRes.blob()
        if (!tilesBlob || tilesBlob.size < 127) {
            throw new Error('Downloaded PMTiles archive is empty or corrupted.')
        }

        const cache = await caches.open(PMTILES_CACHE_NAME)
        await cache.put(cacheKey, new Response(tilesBlob, {
            headers: { 'Content-Type': 'application/octet-stream' },
        }))

        onProgress(45, 'Downloading road network GeoJSON...')
        const roadsRes = await fetch(roadsUrl)
        if (!roadsRes.ok) throw new Error(`Roads fetch failed (${roadsRes.status})`)
        const roadsGeoJson = await roadsRes.json()
        if (roadsGeoJson?.type !== 'FeatureCollection' || !Array.isArray(roadsGeoJson.features)) {
            throw new Error('Invalid road network GeoJSON')
        }

        onProgress(70, 'Downloading hazards & shelter records...')
        const [hazardsRes, sheltersRes] = await Promise.all([
            fetch(hazardsUrl),
            fetch(sheltersUrl),
        ])
        if (!hazardsRes.ok || !sheltersRes.ok) {
            throw new Error('Failed to fetch regional hazards or shelters')
        }
        const staticHazards = await hazardsRes.json()
        const shelters = await sheltersRes.json()

        // Also snapshot live verified/approved hazards from backend within region bbox (best-effort)
        let liveHazards = []
        try {
            const controller = new AbortController()
            const timer = setTimeout(() => controller.abort(), 3000)
            const liveRes = await fetch(`${API_BASE_URL}/api/alerts?limit=100`, { signal: controller.signal })
            clearTimeout(timer)
            if (liveRes.ok) {
                const liveJson = await liveRes.json()
                const alerts = Array.isArray(liveJson?.alerts) ? liveJson.alerts : []
                liveHazards = alerts
                    .filter((a) => (a.status === 'verified' || a.status === 'approved') && a.coordinates?.lat != null && a.coordinates?.lng != null)
                    .filter((a) => {
                        if (!Array.isArray(bbox) || bbox.length < 4) return true
                        const [minLng, minLat, maxLng, maxLat] = bbox
                        const lng = Number(a.coordinates.lng)
                        const lat = Number(a.coordinates.lat)
                        return lng >= minLng && lng <= maxLng && lat >= minLat && lat <= maxLat
                    })
                    .map((a) => ({
                        id: a.id,
                        type: a.type || 'other',
                        title: a.title || 'Verified Hazard',
                        description: a.description || '',
                        location: a.location || '',
                        severity: a.severity || 'high',
                        verificationStatus: a.status,
                        latitude: Number(a.coordinates.lat),
                        longitude: Number(a.coordinates.lng),
                        coordinates: [Number(a.coordinates.lng), Number(a.coordinates.lat)],
                        updatedAt: a.updatedAt || new Date().toISOString(),
                    }))
            }
        } catch {
            // Non-fatal: continue with packaged hazards.json if backend is unreachable
        }

        const hazardMap = new Map()
        if (Array.isArray(staticHazards)) {
            staticHazards.forEach((h) => hazardMap.set(h.id, h))
        }
        liveHazards.forEach((h) => hazardMap.set(h.id, h))
        const hazards = Array.from(hazardMap.values())

        onProgress(85, 'Saving structured data to IndexedDB...')
        const nowIso = new Date().toISOString()

        await offlineDb.transaction(
            'rw',
            offlineDb.regionalPackages,
            offlineDb.roadNetworks,
            offlineDb.hazards,
            offlineDb.shelters,
            async () => {
                await offlineDb.hazards.where('regionId').equals(regionId).delete()
                await offlineDb.shelters.where('regionId').equals(regionId).delete()

                await offlineDb.roadNetworks.put({
                    regionId,
                    version,
                    updatedAt: nowIso,
                    geojson: roadsGeoJson,
                })

                if (Array.isArray(hazards) && hazards.length > 0) {
                    await offlineDb.hazards.bulkPut(
                        hazards.map((h) => ({ ...h, regionId, updatedAt: h.updatedAt || nowIso }))
                    )
                }

                if (Array.isArray(shelters) && shelters.length > 0) {
                    await offlineDb.shelters.bulkPut(
                        shelters.map((s) => ({ ...s, regionId, updatedAt: s.updatedAt || nowIso }))
                    )
                }

                await offlineDb.regionalPackages.put({
                    regionId,
                    name,
                    version,
                    bbox,
                    cacheKey,
                    status: 'verifying',
                    lastUpdatedAt: nowIso,
                    sizeBytes: tilesBlob.size,
                })
            }
        )

        // Read-back verification: ensure Cache API & IndexedDB actually persisted readable PMTiles + GeoJSON
        onProgress(95, 'Verifying stored offline map data...')
        const cachedMatch = await cache.match(cacheKey)
        if (!cachedMatch) {
            throw new Error('Verification failed: PMTiles not found in Cache Storage.')
        }
        const verifiedBlob = await cachedMatch.blob()
        const pmInstance = new PMTiles(new CacheApiPMTilesSource(cacheKey, verifiedBlob))
        const header = await pmInstance.getHeader()
        if (!header || header.specVersion !== 3 || header.numAddressedTiles < 1) {
            throw new Error('Verification failed: Invalid or empty PMTiles v3 archive.')
        }

        const [verifiedRoads, verifiedPkg] = await Promise.all([
            offlineDb.roadNetworks.get(regionId),
            offlineDb.regionalPackages.get(regionId),
        ])
        if (!verifiedPkg || !verifiedRoads?.geojson?.features?.length) {
            throw new Error('Verification failed: Road network missing from IndexedDB.')
        }

        await offlineDb.regionalPackages.update(regionId, { status: 'ready' })

        onProgress(100, 'Regional package verified & ready for offline use.')
        return { ok: true, regionId, lastUpdatedAt: nowIso, sizeBytes: tilesBlob.size }
    } catch (err) {
        try {
            const cache = await caches.open(PMTILES_CACHE_NAME)
            await cache.delete(cacheKey)
        } catch {
            // Ignore cache cleanup failure
        }

        const isQuotaError =
            err?.name === 'QuotaExceededError' ||
            /quota|storage/i.test(err?.message || '')
        const friendlyMessage = isQuotaError
            ? 'Insufficient browser storage quota. Free up space or delete unused packages.'
            : (err?.message || 'Download failed')

        await offlineDb.regionalPackages.put({
            regionId,
            name,
            version,
            bbox,
            status: 'error',
            errorMessage: friendlyMessage,
            lastUpdatedAt: null,
            sizeBytes: 0,
        })
        throw new Error(friendlyMessage)
    } finally {
        activeDownloads.delete(regionId)
    }
}

/**
 * Load a cached PMTiles archive from Cache Storage for MapLibre's pmtiles:// protocol.
 */
export async function getOfflinePMTilesInstance(regionId) {
    const pkg = await offlineDb.regionalPackages.get(regionId)
    if (!pkg || pkg.status !== 'ready' || !pkg.cacheKey) return null

    const cache = await caches.open(PMTILES_CACHE_NAME)
    const match = await cache.match(pkg.cacheKey)
    if (!match) return null

    const blob = await match.blob()
    return new PMTiles(new CacheApiPMTilesSource(pkg.cacheKey, blob))
}

/**
 * Remove a downloaded package from both Cache API and IndexedDB.
 */
export async function deleteRegionalPackage(regionId) {
    const pkg = await offlineDb.regionalPackages.get(regionId)
    if (pkg?.cacheKey) {
        const cache = await caches.open(PMTILES_CACHE_NAME)
        await cache.delete(pkg.cacheKey)
    }

    await offlineDb.transaction(
        'rw',
        offlineDb.regionalPackages,
        offlineDb.roadNetworks,
        offlineDb.hazards,
        offlineDb.shelters,
        async () => {
            await offlineDb.regionalPackages.delete(regionId)
            await offlineDb.roadNetworks.delete(regionId)
            await offlineDb.hazards.where('regionId').equals(regionId).delete()
            await offlineDb.shelters.where('regionId').equals(regionId).delete()
        }
    )
}

/**
 * Return browser storage usage and available quota.
 */
export async function getOfflineStorageEstimate() {
    if (typeof navigator === 'undefined' || !navigator.storage?.estimate) {
        return { supported: false, usageBytes: 0, quotaBytes: 0, availableBytes: 0 }
    }
    try {
        const { usage = 0, quota = 0 } = await navigator.storage.estimate()
        return {
            supported: true,
            usageBytes: usage,
            quotaBytes: quota,
            availableBytes: Math.max(0, quota - usage),
        }
    } catch {
        return { supported: false, usageBytes: 0, quotaBytes: 0, availableBytes: 0 }
    }
}

/**
 * Pick the best ready offline regional package matching a coordinate (or the first ready package).
 */
export async function findBestOfflineRegionId(lng = null, lat = null) {
    const all = await offlineDb.regionalPackages.toArray()
    const ready = all.filter((p) => p.status === 'ready')
    if (ready.length === 0) return null

    if (lng != null && lat != null) {
        const match = ready.find((p) => {
            if (!Array.isArray(p.bbox) || p.bbox.length < 4) return false
            const [minLng, minLat, maxLng, maxLat] = p.bbox
            return lng >= minLng && lng <= maxLng && lat >= minLat && lat <= maxLat
        })
        if (match) return match.regionId
    }
    return ready[0].regionId
}

/**
 * Load all locally persisted regional package data for offline map rendering.
 */
export async function getOfflinePackageData(regionId = 'odisha-bhubaneswar-block') {
    const [pkg, roadNetwork, hazards, shelters, queueItems] = await Promise.all([
        offlineDb.regionalPackages.get(regionId),
        offlineDb.roadNetworks.get(regionId),
        offlineDb.hazards.where('regionId').equals(regionId).toArray(),
        offlineDb.shelters.where('regionId').equals(regionId).toArray(),
        offlineDb.syncQueue.toArray(),
    ])

    const pendingReports = (queueItems || [])
        .filter((item) => item?.payload?.coordinates?.lat != null && item?.payload?.coordinates?.lng != null)
        .map((item) => ({
            id: `sync-${item.localId}`,
            title: item.payload.title || item.payload.hazardTag || 'Offline Hazard Report',
            description: item.payload.notes || item.payload.description || 'Submitted offline — pending server verification & sync.',
            type: item.payload.hazardType || item.payload.type || 'other',
            severity: item.payload.severity || 'moderate',
            location: item.payload.location || 'Reported Offline',
            latitude: Number(item.payload.coordinates.lat),
            longitude: Number(item.payload.coordinates.lng),
            coordinates: [Number(item.payload.coordinates.lng), Number(item.payload.coordinates.lat)],
            updatedAt: item.createdAt,
            verificationStatus: 'pending_sync',
            isPendingSync: true,
        }))

    return { pkg, roadNetwork, hazards, shelters, pendingReports }
}
