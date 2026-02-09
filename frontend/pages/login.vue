<template>
  <div>
    <LoginForm />
  </div>
</template>

<script setup lang="ts">
import { useToast } from '~/components/ui/toast'

const { toast } = useToast()

// Set page meta tags
useMeta({
  title: 'Login',
  description:
    'Sign in to Allianz SEO Brief platform. Access your SEO analysis tools, content optimization features, and comprehensive digital marketing insights.'
})

definePageMeta({
  layout: 'guest'
})

const route = useRoute()

onMounted(() => {
  if (route.query.error) {
    const errorMessage = getErrorMessage(route.query.error as string)
    toast({
      title: errorMessage,
      variant: 'destructive'
    })
  }

  if (route.query.redirect) {
    useCookie('redirect', {
      path: '/',
      maxAge: 60 * 60 * 24,
      sameSite: 'strict',
      secure: true
    }).value = route.query.redirect as string
  } else {
    useCookie('redirect').value = null
  }
})

function getErrorMessage(errorCode: string): string {
  const errorMessages: Record<string, string> = {
    no_permissions: "You don't have permissions to access this page",
    user_not_found: 'User not found in database after OAuth authentication'
  }
  return errorMessages[errorCode] || 'An error occurred'
}
</script>
