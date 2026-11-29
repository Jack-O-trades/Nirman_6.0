import { useEffect, useState } from 'react'
import { offlineDb } from '@/lib/offlineDb'
import { useNetwork } from '@/context/NetworkContext'
import {
    downloadRegionalPackage,
    deleteRegionalPackage,
    getPackageFreshness,
    getOfflineStorageEstimate,
} from '@/services/regionalPackageService'

// Starter catalog — replace URLs with your backend /api/offline-packages endpoint when ready
const AVAILABLE_REGIONS = [
    {
        regionId: 'odisha-bhubaneswar-block',
        name: 'Bhubaneswar Block (+ 5km Margin)',
        version: '2026.11.1',
        estimatedSizeMB: '~16 MB (Tiles + Roads)',
        zoomRange: 'z11–z15',
        bbox: [85.75, 20.20, 85.92, 20.36],
        pmtilesUrl: '/offline-packages/bhubaneswar/tiles.pmtiles',
        roadsUrl: '/offline-packages/bhubaneswar/roads.geojson',
        hazardsUrl: '/offline-packages/bhubaneswar/hazards.json',
        sheltersUrl: '/offline-packages/bhubaneswar/shelters.json',
    },
]

function formatBytes(bytes) {
    if (!bytes) return '0 B'
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export default function OfflinePackagesPanel() {
    const { isOnline } = useNetwork()
    const [installed, setInstalled] = useState({})
    const [storage, setStorage] = useState(null)
    const [progress, setProgress] = useState(null)
    const [error, setError] = useState(null)

    const loadInstalled = async () => {
        const [rows, est] = await Promise.all([
            offlineDb.regionalPackages.toArray(),
            getOfflineStorageEstimate(),
        ])
        const map = {}
        rows.forEach((r) => {
            map[r.regionId] = r
        })
        setInstalled(map)
        setStorage(est)
    }

    useEffect(() => {
        loadInstalled()
    }, [])

    const handleDownload = async (region) => {
        setError(null)
        try {
            await downloadRegionalPackage(region, (pct, msg) =>
                setProgress({ regionId: region.regionId, pct, msg })
            )
            await loadInstalled()
        } catch (err) {
            setError(err.message || 'Download failed')
        } finally {
            setProgress(null)
        }
    }

    const handleDelete = async (regionId) => {
        await deleteRegionalPackage(regionId)
        await loadInstalled()
    }

    return (
        <div className="rounded-xl border border-slate-700 bg-slate-900 p-4 text-slate-100 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                    <h3 className="text-base font-semibold">Offline Regional Map Packages</h3>
                    <p className="text-xs text-slate-400">
                        Download your Block (+ safety margin) before connectivity drops. Includes
                        offline PMTiles, road graph, shelters, and last-known hazards.
                    </p>
                </div>
                {storage?.supported && (
                    <div className="text-[11px] text-slate-300 bg-slate-800/80 border border-slate-700 rounded-md px-2.5 py-1 whitespace-nowrap">
                        Storage: {formatBytes(storage.usageBytes)} used • {formatBytes(storage.availableBytes)} free
                    </div>
                )}
            </div>

            {error && (
                <div className="rounded bg-red-900/50 border border-red-700 px-3 py-2 text-xs text-red-200">
                    {error}
                </div>
            )}

            {AVAILABLE_REGIONS.map((region) => {
                const pkg = installed[region.regionId]
                const isReady = pkg?.status === 'ready'
                const freshness = isReady ? getPackageFreshness(pkg.lastUpdatedAt) : null
                const isDownloading = progress?.regionId === region.regionId

                return (
                    <div
                        key={region.regionId}
                        className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3"
                    >
                        <div className="space-y-1">
                            <div className="font-medium text-sm">{region.name}</div>
                            <div className="text-xs text-slate-400">
                                v{region.version} • {region.zoomRange} • Est. {region.estimatedSizeMB}
                                {isReady && pkg.sizeBytes ? ` (Stored tiles: ${formatBytes(pkg.sizeBytes)})` : ''}
                            </div>
                            <div className="text-[11px] text-slate-500">
                                Coverage: [{region.bbox.join(', ')}]
                                {isReady && pkg.lastUpdatedAt ? ` • Saved ${new Date(pkg.lastUpdatedAt).toLocaleString()}` : ''}
                            </div>

                            {pkg?.status === 'error' && (
                                <div className="text-xs text-red-400">
                                    Last download failed: {pkg.errorMessage || 'Unknown error'}
                                </div>
                            )}

                            {isReady && freshness && (
                                <div
                                    className={`inline-block text-[11px] font-medium px-2 py-0.5 rounded ${freshness.isStale
                                            ? 'bg-amber-900/60 text-amber-300'
                                            : 'bg-emerald-900/50 text-emerald-300'
                                        }`}
                                >
                                    {freshness.label} — Offline hazards may be outdated
                                </div>
                            )}

                            {isDownloading && (
                                <div className="space-y-1 pt-1">
                                    <div className="text-xs text-sky-400">
                                        {progress.pct}% — {progress.msg}
                                    </div>
                                    <div className="w-full max-w-xs h-1.5 bg-slate-800 rounded overflow-hidden">
                                        <div
                                            className="h-full bg-sky-500 transition-all duration-200"
                                            style={{ width: `${progress.pct}%` }}
                                        />
                                    </div>
                                </div>
                            )}
                        </div>

                        <div className="flex items-center gap-2">
                            <button
                                disabled={!isOnline || isDownloading}
                                onClick={() => handleDownload(region)}
                                className="px-3 py-1.5 rounded text-xs font-medium bg-sky-600 hover:bg-sky-500 disabled:opacity-40"
                            >
                                {isReady ? 'Refresh' : 'Download'}
                            </button>

                            {isReady && (
                                <button
                                    onClick={() => handleDelete(region.regionId)}
                                    className="px-3 py-1.5 rounded text-xs font-medium bg-slate-800 hover:bg-red-900/60 text-slate-300"
                                >
                                    Delete
                                </button>
                            )}
                        </div>
                    </div>
                )
            })}
        </div>
    )
}