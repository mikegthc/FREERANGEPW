import { useAuthStore } from '~/store/auth'

export default defineNuxtRouteMiddleware((to) => {
  const authStore = useAuthStore()
  
  // Public routes that don't require authentication
  const publicRoutes = ['/login']
  
  console.log('Auth middleware:', {
    path: to.path,
    isAuthenticated: authStore.isAuthenticated,
    hasUser: !!authStore.user,
    isPublicRoute: publicRoutes.includes(to.path)
  })
  
  // If not authenticated and trying to access a protected route, redirect to login
  if (!authStore.isAuthenticated && !publicRoutes.includes(to.path)) {
    console.log('Auth middleware: Unauthorized access attempt, redirecting to login')
    return navigateTo('/login', {
      replace: true
    })
  }
}) 