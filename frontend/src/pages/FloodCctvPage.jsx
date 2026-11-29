import { useState, useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import {
  Video,
  Upload,
  Waves,
  TrendingUp,
  TrendingDown,
  Minus,
  AlertTriangle,
  Info,
  Camera,
  Clock,
  Cpu,
  CheckCircle,
} from 'lucide-react'
import './FloodCctvPage.css'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:3001'

const ALLOWED_VIDEO_TYPES = new Set([
  'video/mp4',
  'video/x-msvideo',
  'video/quicktime',
  'video/x-matroska',
])
const ALLOWED_EXTENSIONS = /\.(mp4|avi|mov|mkv)$/i

const CAMERAS = [
  { id: 'camera_001', label: 'Camera 001 — Riverdale Bridge North' },
  { id: 'camera_002', label: 'Camera 002 — Eastvale Weir Station' },
  { id: 'default', label: 'Default — Generic River CCTV' },
]

export default function FloodCctvPage() {
  const location = useLocation()
  const preloadedResult = location.state?.preloadedResult || null
  const [videoFile, setVideoFile] = useState(null)
  const [cameraId, setCameraId] = useState(preloadedResult?.camera_id || 'camera_001')
  const [analysisMode, setAnalysisMode] = useState(preloadedResult?.analysis_mode || 'roi_based')
  const [intervalSec, setIntervalSec] = useState('1.0')
  const [status, setStatus] = useState(preloadedResult ? 'done' : 'idle') // idle | processing | done | error
  const [errorMsg, setErrorMsg] = useState('')
  const [result, setResult] = useState(preloadedResult)
  const [serviceHealth, setServiceHealth] = useState(null)

  useEffect(() => {
    let active = true
    fetch(`${API_BASE}/api/flood-cctv/health`)
      .then(r => (r.ok ? r.json() : null))
      .then(data => {
        if (active && data) setServiceHealth(data)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  function handleFileChange(e) {
    const file = e.target.files?.[0]
    setErrorMsg('')
    if (!file) return

    const validExt = ALLOWED_EXTENSIONS.test(file.name)
    const validMime = !file.type || ALLOWED_VIDEO_TYPES.has(file.type)
    if (!validExt || !validMime) {
      setVideoFile(null)
      setErrorMsg(
        'Only CCTV video files (.mp4, .avi, .mov, .mkv) are accepted here. For standalone disaster photos, use New Report.'
      )
      return
    }
    setVideoFile(file)
  }

  async function handleAnalyze(e) {
    e.preventDefault()
    if (!videoFile) {
      setErrorMsg('Please select a river CCTV video file first.')
      return
    }

    setStatus('processing')
    setErrorMsg('')
    try {
      const form = new FormData()
      form.append('video', videoFile)
      form.append('camera_id', cameraId)
      form.append('analysis_mode', analysisMode)
      form.append('interval_seconds', intervalSec)

      const res = await fetch(`${API_BASE}/api/flood-cctv/analyze/video`, {
        method: 'POST',
        body: form,
      })
      const data = await res.json()
      if (!res.ok) {
        throw new Error(data?.detail || data?.error || 'Flood CCTV analysis failed.')
      }
      setResult(data)
      setStatus('done')
    } catch (err) {
      setErrorMsg(err.message || 'Unable to reach River CCTV Flood Assessment service.')
      setStatus('error')
    }
  }

  const renderTrendIcon = (trend) => {
    if (trend === 'INCREASING') return <TrendingUp size={16} />
    if (trend === 'DECREASING') return <TrendingDown size={16} />
    return <Minus size={16} />
  }

  return (
    <div className="fc-page animate-fade-in">
      {/* Header */}
      <header className="fc-header">
        <div>
          <div className="fc-eyebrow">
            <Waves size={14} />
            <span>Independent DINOv2 + Mask2Former Video Pipeline</span>
          </div>
          <h1 className="fc-title">River CCTV Flood Monitoring</h1>
          <p className="fc-subtitle">
            Upload river CCTV footage to segment water regions, compute ROI / reference-normalized water ratios, and track temporal flood trends.
          </p>
        </div>

        {serviceHealth?.gpu && (
          <div className={`fc-gpu-pill ${serviceHealth.gpu.cuda_available ? 'fc-gpu-pill--cuda' : ''}`}>
            <Cpu size={14} />
            <span>
              {serviceHealth.gpu.cuda_available
                ? `${serviceHealth.gpu.gpu_name} (${serviceHealth.gpu.total_vram_mb} MB)`
                : `Device: ${serviceHealth.gpu.selected_device}`}
            </span>
          </div>
        )}
      </header>

      {/* Upload & Controls */}
      <form className="fc-controls-card" onSubmit={handleAnalyze}>
        <div className="fc-controls-grid">
          <div className="fc-field fc-field--wide">
            <label htmlFor="fc-video-input">CCTV Video Upload (MP4 / AVI / MOV / MKV only)</label>
            <label className="fc-dropzone" htmlFor="fc-video-input">
              <Upload size={18} />
              <span>{videoFile ? `${videoFile.name} (${(videoFile.size / (1024 * 1024)).toFixed(2)} MB)` : 'Choose CCTV video file…'}</span>
              <input
                id="fc-video-input"
                type="file"
                accept="video/mp4,video/x-msvideo,video/quicktime,video/x-matroska,.mp4,.avi,.mov,.mkv"
                onChange={handleFileChange}
                hidden
              />
            </label>
          </div>

          <div className="fc-field">
            <label htmlFor="fc-camera-select">Camera Station</label>
            <select id="fc-camera-select" value={cameraId} onChange={e => setCameraId(e.target.value)}>
              {CAMERAS.map(c => (
                <option key={c.id} value={c.id}>{c.label}</option>
              ))}
            </select>
          </div>

          <div className="fc-field">
            <label htmlFor="fc-mode-select">Calculation Mode</label>
            <select id="fc-mode-select" value={analysisMode} onChange={e => setAnalysisMode(e.target.value)}>
              <option value="roi_based">ROI-Based Ratio (%)</option>
              <option value="reference_normalized">Reference-Normalized Score (%)</option>
            </select>
          </div>

          <div className="fc-field">
            <label htmlFor="fc-interval-input">Frame Sample Interval (sec)</label>
            <input
              id="fc-interval-input"
              type="number"
              min="0.2"
              max="10"
              step="0.2"
              value={intervalSec}
              onChange={e => setIntervalSec(e.target.value)}
            />
          </div>
        </div>

        <div className="fc-actions-row">
          <button type="submit" className="btn btn-primary" disabled={status === 'processing'}>
            <Video size={16} />
            <span>{status === 'processing' ? 'Analyzing CCTV Frames…' : 'Analyze CCTV Video'}</span>
          </button>
          <span className="fc-status-chip">
            Status: <strong>{status.toUpperCase()}</strong>
          </span>
        </div>

        {errorMsg && (
          <div className="fc-error-box" role="alert">
            <AlertTriangle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}
      </form>

      {/* Results Dashboard */}
      {result && (
        <section className="fc-results">
          {/* Disclaimer Banner */}
          <div className="fc-warning-banner" role="status">
            <Info size={16} />
            <span>{result.warning}</span>
          </div>

          {/* KPI Strip */}
          <div className="fc-kpi-grid">
            <div className="fc-kpi-card">
              <span className="fc-kpi-label">Hazard Level</span>
              <span className={`fc-hazard-badge fc-hazard-badge--${result.hazard_level.toLowerCase()}`}>
                {result.hazard_level}
              </span>
              <span className="fc-kpi-meta">Mode: {result.analysis_mode}</span>
            </div>

            <div className="fc-kpi-card">
              <span className="fc-kpi-label">Current Water-Area Ratio</span>
              <span className="fc-kpi-value">{result.water_area_ratio}%</span>
              <span className="fc-kpi-meta">
                {result.water_pixel_count.toLocaleString()} / {result.valid_roi_pixel_count.toLocaleString()} ROI px
              </span>
            </div>

            <div className="fc-kpi-card">
              <span className="fc-kpi-label">Water Trend</span>
              <span className={`fc-trend-pill fc-trend-pill--${result.trend.toLowerCase()}`}>
                {renderTrendIcon(result.trend)}
                {result.trend}
              </span>
              <span className="fc-kpi-meta">Rate: {result.rate_of_change_per_sec}% / sec</span>
            </div>

            <div className="fc-kpi-card">
              <span className="fc-kpi-label">Camera &amp; Timing</span>
              <span className="fc-kpi-meta-strong">
                <Camera size={13} /> {result.camera_id}
              </span>
              <span className="fc-kpi-meta">
                <Clock size={12} /> {new Date(result.timestamp).toLocaleString()} ({result.processing_time_seconds}s)
              </span>
            </div>
          </div>

          {/* Visuals: Original Frame, Binary Mask, Segmentation Overlay */}
          <div className="fc-visuals-grid">
            <figure className="fc-visual-card">
              <figcaption>Original CCTV Frame</figcaption>
              <img src={result.visualization.original_frame} alt="Original sampled river CCTV frame" />
            </figure>
            <figure className="fc-visual-card">
              <figcaption>Binary Water Mask (Water=1, Non-Water=0)</figcaption>
              <img src={result.visualization.water_mask} alt="Binary water segmentation mask" />
            </figure>
            <figure className="fc-visual-card">
              <figcaption>Water Segmentation Overlay &amp; ROI Boundary</figcaption>
              <img src={result.visualization.overlay} alt="Water segmentation overlay with ROI" />
            </figure>
          </div>

          {/* Temporal Trend Chart */}
          <div className="fc-trend-card">
            <div className="fc-trend-header">
              <h3>Temporal Water-Area Trend</h3>
              <span>{result.frames_processed} frames sampled · {result.processing_fps} FPS</span>
            </div>
            <img
              className="fc-trend-img"
              src={result.visualization.trend_chart}
              alt="Water-area ratio over video time"
            />
          </div>
        </section>
      )}

      {/* Methodology & Limitations */}
      <section className="fc-methodology-card">
        <h3>
          <CheckCircle size={16} />
          <span>Methodology &amp; Known Limitations</span>
        </h3>
        <ul>
          <li>
            <strong>Separate Capability:</strong> This module runs independently from HazardLens&apos;s existing disaster image-classification model and accepts CCTV videos only.
          </li>
          <li>
            <strong>Architecture:</strong> Combines DINOv2 (ViT-S/14) + Multi-Scale FPN adapter and Mask2Former (Swin-Tiny ADE20K) semantic water segmentation with connected-component filtering.
          </li>
          <li>
            <strong>Dual Ratio Modes:</strong> <code>roi_based</code> measures water pixels inside the configured camera ROI (excluding sky/OSD banners); <code>reference_normalized</code> divides by the camera&apos;s calibrated maximum water pixel baseline.
          </li>
          <li>
            <strong>Experimental Thresholds:</strong> Risk tiers (&lt;14% Normal, 14–21% Attention, 21–28% Caution, 28–35% Warning, ≥35% Alert) are research baselines and not official government flood warnings.
          </li>
        </ul>
      </section>
    </div>
  )
}
