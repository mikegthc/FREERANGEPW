<template>
  <Card class="w-[28rem] max-w-full border-0 shadow-none">
    <form @submit="onSubmit">
      <CardHeader class="text-center">
        <CardTitle class="text-2xl"><h1>Login</h1></CardTitle>
        <CardDescription>
          Enter your email below to login to your account
        </CardDescription>
      </CardHeader>
      <CardContent class="text-sm">
        <FormField
          v-slot="{ componentField }"
          name="email">
          <FormItem class="mb-4">
            <FormLabel>Email</FormLabel>
            <FormControl>
              <Input
                type="email"
                placeholder="me@allianz.de"
                v-bind="componentField"
                aria-description="Email address of your user to login"
                :aria-describedby="undefined" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>
        <FormField
          v-slot="{ componentField }"
          name="password">
          <FormItem>
            <div class="flex justify-between items-center">
              <FormLabel>Password</FormLabel>
              <NuxtLink
                href="#"
                class="underline text-sm leading-none">
                Forgot your password?
              </NuxtLink>
            </div>

            <FormControl>
              <Input
                type="password"
                v-bind="componentField"
                aria-description="Password of your user to login"
                :aria-describedby="undefined" />
            </FormControl>

            <FormMessage />
          </FormItem>
        </FormField>
      </CardContent>
      <CardFooter>
        <Button
          type="submit"
          class="w-full">
          Login
        </Button>
      </CardFooter>
    </form>
    <div class="text-center mt-4 text-xs text-gray-500">
      Frontend: {{ frontendVersion.version }} ({{ frontendVersion.build }}) | Backend: {{ backendVersion.version }} ({{ backendVersion.build }})
    </div>
  </Card>
</template>

<script setup lang="ts">
import { toTypedSchema } from '@vee-validate/zod'
import { useForm } from 'vee-validate'
import { h, ref, onMounted } from 'vue'
import * as z from 'zod'
import { useToast } from './ui/toast'
import packageJson from '../package.json'

const frontendVersion = packageJson
let backendVersion = ref({
  version: '...',
  build: '...'
})

const { $auth } = useNuxtApp()

const { toast } = useToast()

const formSchema = toTypedSchema(
  z.object({
    email: z.string().min(2).email('This is not a valid email.').max(320),
    password: z.string().min(2).max(50)
  })
)

const form = useForm({
  validationSchema: formSchema
})

// Fetch backend version
const fetchBackendVersion = async () => {
  try {
    const config = useRuntimeConfig()
    const response = await fetch(`${config.public.backendUrl}/api/v1/version/`)
    if (response.ok) {
      const data = await response.json()
      backendVersion.value = data
    } else {
      backendVersion.value = {version: 'unknown', build: 'unknown'}
    }
  } catch (error) {
    console.error('Failed to fetch backend version:', error)
    backendVersion.value = {version: 'unknown', build: 'unknown'}
  }
}

// Fetch backend version on component mount
onMounted(() => {
  fetchBackendVersion()
})

const onSubmit = form.handleSubmit(async (values) => {
  try {
    await $auth.login(values.email, values.password)
    navigateTo('/')
  } catch (error) {
    toast({
      title: 'Wrong username or password!',
      variant: 'destructive'
    })
  }
})
</script>

<style scoped></style>
