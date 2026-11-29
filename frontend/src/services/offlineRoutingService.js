import PathFinder from 'geojson-path-finder'
import buffer from '@turf/buffer'
import booleanIntersects from '@turf/boolean-intersects'
import distance from '@turf/distance'
import { point, lineString, featureCollection } from '@turf/helpers'
import { offlineDb } from '@/lib/offlineDb'
import { getPackageFreshness } from '@/services/regionalPackageService'

const DEFAULT_REGION_ID = 'odisha-bhubaneswar-block'
const DEFAULT_HAZARD_BUFFER_KM = 0.20 // 200m safety buffer matching map hazard zone
const MAX_SNAP_DISTANCE_KM = 2.0      // Refuse to snap if user is > 2km outside downloaded roads
const AVG_EVAC_SPEED_MPS = 8.33       // ~30 km/h conservative disaster-condition travel speed

/**
 * Convert a stored hazard record into a GeoJSON Polygon buffer.
 */
function buildHazardBuffer(hazard) {
    if (hazard?.geometry?.type === 'Polygon' || hazard?.geometry?.type === 'MultiPolygon') {
        return { type: 'Feature', properties: hazard, geometry: hazard.geometry }
    }

    let coords = null
    if (Array.isArray(hazard?.coordinates) && hazard.coordinates.length >= 2) {
        coords = [Number(hazard.coordinates[0]), Number(hazard.coordinates[1])]
    } else if (hazard?.lng != null && hazard?.lat != null) {
        coords = [Number(hazard.lng), Number(hazard.lat)]
    } else if (hazard?.longitude != null && hazard?.latitude != null) {
        coords = [Number(hazard.longitude), Number(hazard.latitude)]
    }

    if (!coords || Number.isNaN(coords[0]) || Number.isNaN(coords[1])) return null

    const radiusKm = hazard.radiusKm || DEFAULT_HAZARD_BUFFER_KM
    return buffer(point(coords), radiusKm, { units: 'kilometers' })
}

/**
 * Snap a [lng, lat] coordinate to the nearest vertex present in a LineString FeatureCollection.
 */
function snapToNearestVertex(coord, roadFeatureCollection) {
    const target = point(coord)
    let bestCoord = null
    let bestDistKm = Infinity

    for (const feature of roadFeatureCollection.features) {
        const geom = feature.geometry
        if (!geom || geom.type !== 'LineString') continue

        for (const vertex of geom.coordinates) {
            const d = distance(target, point(vertex), { units: 'kilometers' })
            if (d < bestDistKm) {
                bestDistKm = d
                bestCoord = vertex
            }
        }
    }

    if (!bestCoord || bestDistKm > MAX_SNAP_DISTANCE_KM) return null
    return { coord: bestCoord, snapDistanceKm: bestDistKm }
}

/**
 * Run PathFinder on a given FeatureCollection of LineStrings.
 */
function runLocalPathFinder(roadsFC, startCoord, endCoord) {
    if (!roadsFC.features.length) return null

    const snappedStart = snapToNearestVertex(startCoord, roadsFC)
    const snappedEnd = snapToNearestVertex(endCoord, roadsFC)
    if (!snappedStart || !snappedEnd) return null

    const pathFinder = new PathFinder(roadsFC, { precision: 1e-5 })
    const result = pathFinder.findPath(point(snappedStart.coord), point(snappedEnd.coord))

    if (!result || !Array.isArray(result.path) || result.path.length < 2) {
        return null
    }

    const distanceMeters = Math.round(result.weight * 1000)
    const durationSeconds = Math.max(60, Math.round(distanceMeters / AVG_EVAC_SPEED_MPS))

    return {
        geometry: {
            type: 'LineString',
            coordinates: result.path,
        },
        distance: distanceMeters,
        duration: durationSeconds,
    }
}

/**
 * Offline local hazard-avoidance routing using downloaded Dexie data.
 */
export async function calculateOfflineRoute(
    startCoord,
    endCoord,
    { regionId = DEFAULT_REGION_ID, extraHazardPoint = null, includeCachedHazards = true } = {}
) {
    const pkg = await offlineDb.regionalPackages.get(regionId)
    const roadRecord = await offlineDb.roadNetworks.get(regionId)

    if (!pkg || pkg.status !== 'ready' || !roadRecord?.geojson?.features?.length) {
        return {
            error: 'NO_OFFLINE_PACKAGE',
            message: 'No downloaded offline road network found for this region.',
        }
    }

    const freshness = getPackageFreshness(pkg.lastUpdatedAt)
    const [storedHazards, queueItems] = includeCachedHazards
        ? await Promise.all([
            offlineDb.hazards.where('regionId').equals(regionId).toArray(),
            offlineDb.syncQueue.toArray(),
        ])
        : [[], []]

    const pendingHazards = (queueItems || [])
        .filter((item) => item?.payload?.coordinates?.lat != null && item?.payload?.coordinates?.lng != null)
        .map((item) => ({
            id: `sync-${item.localId}`,
            type: item.payload.hazardType || item.payload.type || 'other',
            title: item.payload.title || 'Pending Offline Report',
            coordinates: [Number(item.payload.coordinates.lng), Number(item.payload.coordinates.lat)],
            verificationStatus: 'pending_sync',
            updatedAt: item.createdAt,
        }))

    const activeHazards = [...storedHazards, ...pendingHazards]

    // Build Turf.js hazard buffer polygons
    const hazardBuffers = activeHazards.map(buildHazardBuffer).filter(Boolean)
    if (extraHazardPoint && extraHazardPoint.length >= 2) {
        hazardBuffers.push(buffer(point(extraHazardPoint), DEFAULT_HAZARD_BUFFER_KM, { units: 'kilometers' }))
    }

    const allRoads = roadRecord.geojson
    const safeFeatures = []
    const blockedFeatures = []

    for (const road of allRoads.features) {
        if (road?.geometry?.type !== 'LineString') continue
        const intersectsHazard = hazardBuffers.some((hzPoly) => {
            try {
                return booleanIntersects(road, hzPoly)
            } catch {
                return false
            }
        })

        if (intersectsHazard) {
            blockedFeatures.push(road)
        } else {
            safeFeatures.push(road)
        }
    }

    const safeRoadsFC = featureCollection(safeFeatures)
    const safePath = runLocalPathFinder(safeRoadsFC, startCoord, endCoord)

    const safetyLabel = freshness.isStale
        ? `LIMITED_CONFIDENCE · ${freshness.label}`
        : `LIMITED_CONFIDENCE (OFFLINE · ${freshness.label})`

    // Case 1: Found a local path avoiding all known offline hazard buffers
    if (safePath) {
        const routeGeoJSON = {
            type: 'FeatureCollection',
            features: [{ type: 'Feature', geometry: safePath.geometry }],
        }

        // Also compute the unfiltered direct path so intersecting roads render in red
        const unsafeRoutes = []
        if (hazardBuffers.length > 0) {
            const directPath = runLocalPathFinder(allRoads, startCoord, endCoord)
            if (directPath?.geometry?.coordinates?.length > 1) {
                const directLine = lineString(directPath.geometry.coordinates)
                const crossesHazard = hazardBuffers.some((hzPoly) => {
                    try {
                        return booleanIntersects(directLine, hzPoly)
                    } catch {
                        return false
                    }
                })
                if (crossesHazard) {
                    unsafeRoutes.push({
                        id: 'offline-unsafe-0',
                        geometry: directPath.geometry,
                        distance: directPath.distance,
                        duration: directPath.duration,
                        safety: 'UNSAFE',
                    })
                }
            }
        }

        const recommended = {
            id: 'offline-local-0',
            geometry: safePath.geometry,
            distance: safePath.distance,
            duration: safePath.duration,
            hazardExposure: 0,
            safety: safetyLabel,
            steps: [
                {
                    name: 'Follow highlighted offline evacuation corridor',
                    distance: safePath.distance,
                    maneuver: {
                        instruction: `Offline route (${freshness.label}) — verify road conditions visually`,
                    },
                },
            ],
        }

        return {
            isOffline: true,
            datasetLastUpdatedAt: pkg.lastUpdatedAt,
            datasetFreshness: freshness,
            geojson: routeGeoJSON,
            recommended_route: recommended,
            route: null,
            alternatives: [],
            unsafe_routes: unsafeRoutes,
            hazards: activeHazards,
            distance: safePath.distance,
            duration: safePath.duration,
            steps: recommended.steps,
        }
    }

    // Case 2: No hazard-free path found — check if a route exists ONLY through blocked roads
    const blockedOnlyPath = runLocalPathFinder(allRoads, startCoord, endCoord)
    const unsafeRoutes = blockedOnlyPath
        ? [
            {
                id: 'offline-unsafe-0',
                geometry: blockedOnlyPath.geometry,
                distance: blockedOnlyPath.distance,
                duration: blockedOnlyPath.duration,
                safety: 'UNSAFE',
            },
        ]
        : []

    // Never fabricate a safe route — return recommended_route: null so UI shows "NO SAFE ROUTE FOUND"
    return {
        isOffline: true,
        datasetLastUpdatedAt: pkg.lastUpdatedAt,
        datasetFreshness: freshness,
        geojson: null,
        recommended_route: null,
        route: null,
        alternatives: [],
        unsafe_routes: unsafeRoutes,
        hazards: activeHazards,
        distance: null,
        duration: null,
        steps: [],
    }
}

/**
 * Retrieve downloaded OSDMA shelters from IndexedDB sorted by distance when offline.
 */
export async function getOfflineNearbyShelters(lat, lng, regionId = DEFAULT_REGION_ID) {
    const shelters = await offlineDb.shelters.where('regionId').equals(regionId).toArray()
    const origin = point([lng, lat])

    const official_shelters = shelters
        .map((s) => {
            const sLat = Number(s.latitude ?? s.lat)
            const sLng = Number(s.longitude ?? s.lng)
            if (Number.isNaN(sLat) || Number.isNaN(sLng)) return null
            const distMeters = Math.round(distance(origin, point([sLng, sLat]), { units: 'kilometers' }) * 1000)
            return {
                ...s,
                latitude: sLat,
                longitude: sLng,
                distance: distMeters,
            }
        })
        .filter(Boolean)
        .sort((a, b) => a.distance - b.distance)

    return { official_shelters, temporary_camps: [] }
}