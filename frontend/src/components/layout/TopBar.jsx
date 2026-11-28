import { useState, useRef, useEffect, useMemo } from 'react'
import { Link, useNavigate, useLocation } from 'react-router-dom'
import {
  Bell, Search, ChevronDown, Menu, User, Settings, LogOut,
  Sun, Moon, Wifi, WifiOff, ShieldAlert, X
} from 'lucide-react'
import { useAuth } from '../../context/AuthContext'
import { useAlerts } from '../../context/AlertsContext'
import { useTheme } from '../../context/ThemeContext'
import { useNetwork } from '../../context/NetworkContext'
import './TopBar.css'

const STROKE = 1.75

/* ─── Avatar ─── */
function UserAvatar({ user, size = 'sm' }) {
  const initials = useMemo(() => {
    if (!user?.name) return user?.avatar || 'U'
    const parts = user.name.trim().split(/\s+/)
    if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase()
    return user.name.slice(0, 2).toUpperCase()
  }, [user])

  return (
    <span className={`topbar-avatar topbar-avatar--${size}`} aria-hidden="true">
      {initials}
    </span>
  )
}

/* Routes where the page renders its own dedicated search */
const ROUTES_WITH_OWN_SEARCH = ['/dashboard/live-map']

export default function TopBar({
  onMenuClick,
  menuOpen,
  brandName = 'HazardLens',
  contextLabel = 'Hazard monitoring',
  searchPlaceholder = 'Search anything…',
}) {
  const { user, logout } = useAuth()
  const { unreadNotificationCount = 0 } = useAlerts()
  const { theme, toggleTheme } = useTheme()
  const { isOnline } = useNetwork()
  const navigate = useNavigate()
  const location = useLocation()

  const [dropOpen, setDropOpen] = useState(false)
  const [searchValue, setSearchValue] = useState('')
  const dropRef = useRef(null)
  const triggerRef = useRef(null)
  const searchInputRef = useRef(null)

  const hideGenericSearch = ROUTES_WITH_OWN_SEARCH.some(route =>
    location.pathname.startsWith(route)
  )

  const isMac = useMemo(() => {
    return typeof navigator !== 'undefined' && /Mac|iPod|iPhone|iPad/.test(navigator.platform)
  }, [])

  /* Global shortcut: Cmd/Ctrl + K focuses search */
  useEffect(() => {
    function handleGlobalKeyDown(e) {
      if ((e.metaKey || e.ctrlKey) && (e.key === 'k' || e.key === 'K')) {
        if (!hideGenericSearch && searchInputRef.current) {
          e.preventDefault()
          searchInputRef.current.focus()
        }
      }
    }
    window.addEventListener('keydown', handleGlobalKeyDown)
    return () => window.removeEventListener('keydown', handleGlobalKeyDown)
  }, [hideGenericSearch])

  /* Close dropdown on outside click and Escape */
  useEffect(() => {
    if (!dropOpen) return undefined

    function handleOutside(e) {
      if (dropRef.current && !dropRef.current.contains(e.target)) {
        setDropOpen(false)
      }
    }
    function handleKeyDown(e) {
      if (e.key === 'Escape') {
        setDropOpen(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('mousedown', handleOutside)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleOutside)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [dropOpen])

  function goTo(path) {
    setDropOpen(false)
    navigate(path)
  }

  function handleLogout() {
    setDropOpen(false)
    logout()
    navigate('/')
  }

  const nextTheme = theme === 'light' ? 'dark' : 'light'

  return (
    <header className="topbar">
      {/* ── Left: mobile menu toggle + brand ── */}
      <div className="topbar-left">
        {onMenuClick && (
          <button
            type="button"
            className="topbar-btn topbar-btn--icon topbar-menu-btn"
            onClick={onMenuClick}
            aria-label={menuOpen ? 'Close sidebar navigation' : 'Open sidebar navigation'}
            aria-expanded={menuOpen}
            id="topbar-menu-btn"
          >
            {menuOpen
              ? <X size={16} strokeWidth={STROKE} aria-hidden="true" />
              : <Menu size={16} strokeWidth={STROKE} aria-hidden="true" />}
          </button>
        )}

        <Link to="/dashboard" className="topbar-brand" title={`${brandName} — ${contextLabel}`}>
          <span className="topbar-brand-icon-wrap" aria-hidden="true">
            <ShieldAlert size={18} strokeWidth={STROKE} />
          </span>
          <span className="topbar-brand-name">{brandName}</span>
          <span className="topbar-brand-sep" aria-hidden="true" />
          <span className="topbar-brand-context">{contextLabel}</span>
        </Link>
      </div>

      {/* ── Center: command search ── */}
      {!hideGenericSearch && (
        <div id="topbar-search-target" className="topbar-search-wrap">
          <Search size={16} strokeWidth={STROKE} className="topbar-search-icon" aria-hidden="true" />
          <input
            ref={searchInputRef}
            type="search"
            value={searchValue}
            onChange={(e) => setSearchValue(e.target.value)}
            className="topbar-search-input"
            placeholder={searchPlaceholder}
            aria-label="Search incidents and locations"
            id="topbar-search"
          />
          <kbd
            className="topbar-kbd"
            aria-hidden="true"
            title={`Press ${isMac ? '⌘K' : 'Ctrl+K'} to search`}
          >
            {isMac ? '⌘ K' : 'Ctrl K'}
          </kbd>
        </div>
      )}

      {/* ── Right: status, theme, notifications, account ── */}
      <div className="topbar-right">
        <div
          className={`topbar-status-pill ${isOnline ? 'topbar-status-pill--online' : 'topbar-status-pill--offline'}`}
          title={isOnline ? 'Telemetry feeds connected and active' : 'Network disconnected. Local offline caching active.'}
          role="status"
          aria-live="polite"
          id="topbar-network-status"
        >
          {isOnline
            ? <Wifi size={14} strokeWidth={STROKE} aria-hidden="true" />
            : <WifiOff size={14} strokeWidth={STROKE} aria-hidden="true" />}
          <span className="topbar-status-text">{isOnline ? 'Online' : 'Offline'}</span>
        </div>

        <button
          type="button"
          className="topbar-btn topbar-btn--icon"
          onClick={toggleTheme}
          aria-label={`Switch to ${nextTheme} theme`}
          title={`Switch to ${nextTheme} theme`}
          id="topbar-theme-toggle"
        >
          {theme === 'light'
            ? <Moon size={16} strokeWidth={STROKE} aria-hidden="true" />
            : <Sun size={16} strokeWidth={STROKE} aria-hidden="true" />}
        </button>

        <button
          type="button"
          className="topbar-btn topbar-btn--icon topbar-bell-btn"
          onClick={() => navigate('/dashboard/notifications')}
          aria-label={
            unreadNotificationCount > 0
              ? `Notifications: ${unreadNotificationCount} unread`
              : 'Notifications'
          }
          title={
            unreadNotificationCount > 0
              ? `${unreadNotificationCount} unread notifications`
              : 'Notifications'
          }
          id="topbar-bell"
        >
          <Bell size={16} strokeWidth={STROKE} aria-hidden="true" />
          {unreadNotificationCount > 0 && (
            <span className="topbar-dot" aria-hidden="true" />
          )}
        </button>

        <div className="topbar-divider" aria-hidden="true" />

        {/* Account trigger + dropdown */}
        <div className="topbar-user-wrap" ref={dropRef}>
          <button
            type="button"
            ref={triggerRef}
            className={`topbar-user-trigger ${dropOpen ? 'topbar-user-trigger--active' : ''}`}
            onClick={() => setDropOpen(v => !v)}
            aria-label="User profile and account settings"
            aria-expanded={dropOpen}
            aria-haspopup="menu"
            id="topbar-user"
          >
            <UserAvatar user={user} size="sm" />
            <span className="topbar-user-name">{user?.name || 'Operator'}</span>
            <ChevronDown
              size={14}
              strokeWidth={STROKE}
              aria-hidden="true"
              className={`topbar-chevron ${dropOpen ? 'topbar-chevron--flipped' : ''}`}
            />
          </button>

          {dropOpen && (
            <div className="topbar-dropdown" role="menu" aria-labelledby="topbar-user">
              <div className="topbar-dropdown-header">
                <UserAvatar user={user} size="md" />
                <div className="topbar-dropdown-user-info">
                  <span className="topbar-dropdown-name">{user?.name || 'Operator'}</span>
                  <span className="topbar-dropdown-email">{user?.email || 'operator@hazardlens.civic'}</span>
                  <span className="topbar-dropdown-role-chip">{user?.role || 'Emergency Staff'}</span>
                </div>
              </div>

              <div className="topbar-dropdown-divider" role="separator" />

              <div className="topbar-dropdown-section">
                <button
                  type="button"
                  className="topbar-dropdown-item"
                  role="menuitem"
                  id="drop-profile"
                  onClick={() => goTo('/dashboard/profile')}
                >
                  <User size={16} strokeWidth={STROKE} className="topbar-dropdown-icon" aria-hidden="true" />
                  <span>Profile overview</span>
                </button>

                <button
                  type="button"
                  className="topbar-dropdown-item"
                  role="menuitem"
                  id="drop-settings"
                  onClick={() => goTo('/dashboard/settings')}
                >
                  <Settings size={16} strokeWidth={STROKE} className="topbar-dropdown-icon" aria-hidden="true" />
                  <span>System settings</span>
                </button>
              </div>

              <div className="topbar-dropdown-divider" role="separator" />

              <div className="topbar-dropdown-section">
                <button
                  type="button"
                  className="topbar-dropdown-item topbar-dropdown-item--danger"
                  role="menuitem"
                  id="drop-signout"
                  onClick={handleLogout}
                >
                  <LogOut size={16} strokeWidth={STROKE} className="topbar-dropdown-icon" aria-hidden="true" />
                  <span>Sign out</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}