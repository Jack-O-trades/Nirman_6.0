import express from 'express'

const router = express.Router()
const FLOOD_CCTV_URL = process.env.FLOOD_CCTV_AI_URL || 'http://127.0.0.1:8001'

async function proxyJsonGet(targetPath, res) {
  try {
    const upstream = await fetch(`${FLOOD_CCTV_URL}/flood-cctv${targetPath}`)
    const data = await upstream.json()
    return res.status(upstream.status).json(data)
  } catch (err) {
    return res.status(503).json({
      error: 'River CCTV Flood Assessment service is unavailable.',
      details: err.message,
    })
  }
}

router.get('/health', (_req, res) => proxyJsonGet('/health', res))
router.get('/models', (_req, res) => proxyJsonGet('/models', res))
router.get('/cameras/:cameraId/configuration', (req, res) =>
  proxyJsonGet(`/cameras/${encodeURIComponent(req.params.cameraId)}/configuration`, res)
)
router.get('/results/:analysisId', (req, res) =>
  proxyJsonGet(`/results/${encodeURIComponent(req.params.analysisId)}`, res)
)

// Stream multipart video upload directly to FastAPI without buffering in Node memory
router.post('/analyze/video', async (req, res) => {
  try {
    const upstream = await fetch(`${FLOOD_CCTV_URL}/flood-cctv/analyze/video`, {
      method: 'POST',
      headers: {
        ...(req.headers['content-type'] ? { 'content-type': req.headers['content-type'] } : {}),
      },
      body: req,
      duplex: 'half',
    })
    const data = await upstream.json()
    return res.status(upstream.status).json(data)
  } catch (err) {
    return res.status(503).json({
      error: 'Failed to reach River CCTV Flood Assessment service.',
      details: err.message,
    })
  }
})

export default router
