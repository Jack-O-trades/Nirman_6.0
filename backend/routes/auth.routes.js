import { Router } from 'express'
import User from '../models/User.js'
import Admin from '../models/Admin.js'
import { signToken, requireAuth } from '../middleware/auth.middleware.js'
import { normalizePhone, isValidPhone } from '../services/push.service.js'
import {
  isMongoConnected,
  memFindUserByEmail,
  memFindUserByRole,
  memCreateUser,
  memUpdateUserProfile,
  memUpdatePreferences,
  memFindAdminByEmail,
  memTouchAdminLogin,
} from '../services/memoryStore.service.js'

const router = Router()

/**
 * POST /api/auth/register
 * Create a new user account.
 */
router.post('/register', async (req, res, next) => {
  try {
    const { name, email, password, department } = req.body
    const rawPhone = req.body.phone ?? req.body.number

    if (!name?.trim() || !email?.trim() || !password || !String(rawPhone || '').trim()) {
      return res.status(400).json({ error: 'Name, email, phone number, and password are required' })
    }

    if (!isValidPhone(rawPhone)) {
      return res.status(400).json({ error: 'Please provide a valid phone number (10–15 digits) for alerts' })
    }

    if (password.length < 6) {
      return res.status(400).json({ error: 'Password must be at least 6 characters' })
    }

    const normalizedEmail = email.trim().toLowerCase()
    const normalizedPhone = normalizePhone(rawPhone)

    if (!isMongoConnected()) {
      if (memFindUserByEmail(normalizedEmail)) {
        return res.status(409).json({ error: 'Email already registered' })
      }
      const user = await memCreateUser({
        name,
        email: normalizedEmail,
        phone: normalizedPhone,
        password,
        role: 'community',
        department: department || '',
      })
      const token = signToken(user._id, 'user')
      return res.status(201).json({ token, user: user.toSafeJSON() })
    }

    // Check for existing user
    const existing = await User.findOne({ email: normalizedEmail })
    if (existing) {
      return res.status(409).json({ error: 'Email already registered' })
    }

    // Public sign-ups are always community members; elevated roles cannot be self-assigned
    const user = await User.create({
      name: name.trim(),
      email: normalizedEmail,
      phone: normalizedPhone,
      passwordHash: password, // pre-save hook will hash it
      role: 'community',
      department: department || '',
    })

    const token = signToken(user._id, 'user')
    res.status(201).json({
      token,
      user: user.toSafeJSON(),
    })
  } catch (err) {
    next(err)
  }
})

/**
 * POST /api/auth/login
 * Authenticate a regular community/user account from the `users` collection.
 */
router.post('/login', async (req, res, next) => {
  try {
    const { email, password } = req.body

    if (!email?.trim() || !password) {
      return res.status(400).json({ error: 'Email and password are required' })
    }

    const user = isMongoConnected()
      ? await User.findOne({ email: email.trim().toLowerCase() })
      : memFindUserByEmail(email)

    if (!user) {
      return res.status(401).json({ error: 'Invalid email or password' })
    }

    const isMatch = await user.comparePassword(password)
    if (!isMatch) {
      return res.status(401).json({ error: 'Invalid email or password' })
    }

    const token = signToken(user._id, 'user')
    res.json({
      token,
      user: user.toSafeJSON(),
    })
  } catch (err) {
    next(err)
  }
})

/**
 * POST /api/auth/admin/login
 * Authenticate an administrator exclusively against the `admins` collection.
 */
router.post('/admin/login', async (req, res, next) => {
  try {
    const { email, password } = req.body

    if (!email?.trim() || !password) {
      return res.status(400).json({ error: 'Admin email and password are required' })
    }

    if (!isMongoConnected()) {
      const admin = memFindAdminByEmail(email)
      if (!admin || !(await admin.comparePassword(password))) {
        return res.status(401).json({ error: 'Invalid admin credentials' })
      }
      memTouchAdminLogin(admin._id)
      const token = signToken(admin._id, 'admin')
      return res.json({ token, user: admin.toSafeJSON() })
    }

    const admin = await Admin.findOne({ email: email.trim().toLowerCase() })
    if (!admin) {
      return res.status(401).json({ error: 'Invalid admin credentials' })
    }

    const isMatch = await admin.comparePassword(password)
    if (!isMatch) {
      return res.status(401).json({ error: 'Invalid admin credentials' })
    }

    admin.lastLoginAt = new Date()
    await admin.save()

    const token = signToken(admin._id, 'admin')
    res.json({
      token,
      user: admin.toSafeJSON(),
    })
  } catch (err) {
    next(err)
  }
})

/**
 * POST /api/auth/login-role
 * Quick role-based login (for development / demo).
 * Accepts a role key and logs in as the corresponding mock user.
 */
router.post('/login-role', async (req, res, next) => {
  try {
    const { role } = req.body
    const validRoles = ['community', 'reporter', 'verifier', 'corrector']

    if (!role || !validRoles.includes(role)) {
      return res.status(400).json({ error: `Role must be one of: ${validRoles.join(', ')}` })
    }

    const user = isMongoConnected()
      ? await User.findOne({ role })
      : memFindUserByRole(role)
    if (!user) {
      return res.status(404).json({ error: `No user found with role: ${role}` })
    }

    const token = signToken(user._id, 'user')
    res.json({
      token,
      user: user.toSafeJSON(),
    })
  } catch (err) {
    next(err)
  }
})

/**
 * GET /api/auth/me
 * Get current authenticated user's profile.
 */
router.get('/me', requireAuth, async (req, res) => {
  res.json({ user: req.user.toSafeJSON() })
})

/**
 * PUT /api/auth/profile
 * Update the current user's profile.
 */
router.put('/profile', requireAuth, async (req, res, next) => {
  try {
    const { name, email, department, avatarImage } = req.body
    const rawPhone = req.body.phone ?? req.body.number

    if (rawPhone !== undefined && (!String(rawPhone).trim() || !isValidPhone(rawPhone))) {
      return res.status(400).json({ error: 'Please provide a valid phone number (10–15 digits)' })
    }

    if (!isMongoConnected()) {
      const updated = memUpdateUserProfile(req.user._id, {
        name,
        email,
        phone: rawPhone !== undefined ? normalizePhone(rawPhone) : undefined,
        department,
        avatarImage,
      })
      return res.json({ user: updated ? updated.toSafeJSON() : req.user.toSafeJSON() })
    }

    const user = req.user
    if (name) user.name = name
    if (email) user.email = email
    if (rawPhone !== undefined) {
      user.phone = normalizePhone(rawPhone)
    }
    if (department !== undefined) user.department = department
    if (avatarImage !== undefined) user.avatarImage = avatarImage

    await user.save()
    res.json({ user: user.toSafeJSON() })
  } catch (err) {
    next(err)
  }
})

/**
 * PUT /api/auth/preferences
 * Update notification preferences.
 */
router.put('/preferences', requireAuth, async (req, res, next) => {
  try {
    const allowedFields = [
      'alertRole', 'distance', 'severity', 'quietHours',
      'quietStart', 'quietEnd', 'highConfOnly',
      'notifPush', 'notifSms', 'notifEmail', 'notifDigest',
    ]

    if (!isMongoConnected()) {
      const plainUpdates = {}
      for (const key of allowedFields) {
        if (req.body[key] !== undefined) plainUpdates[key] = req.body[key]
      }
      const preferences = memUpdatePreferences(req.user._id, req.isAdminAccount, plainUpdates)
      return res.json({ preferences: preferences || req.user.preferences })
    }

    const updates = {}
    for (const key of allowedFields) {
      if (req.body[key] !== undefined) {
        updates[`preferences.${key}`] = req.body[key]
      }
    }

    const Model = req.isAdminAccount ? Admin : User
    const account = await Model.findByIdAndUpdate(
      req.user._id,
      { $set: updates },
      { new: true }
    )

    res.json({ preferences: account.preferences })
  } catch (err) {
    next(err)
  }
})

export default router
