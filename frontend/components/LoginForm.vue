<template>
  <Card class="w-[28rem] max-w-full bg-none! border-none shadow-none">
    <form @submit="onSubmit">
      <CardHeader class="text-center">
        <CardTitle class="text-2xl"><h1>Login</h1></CardTitle>
        <CardDescription v-if="environment != 'development'">
          AZ AI Marketing Suite
        </CardDescription>
      </CardHeader>
      <CardContent class="text-sm">
        <Button
          type="button"
          class="w-full"
          @click="loginWithAllianz"
          v-if="environment != 'development'">
          Sign in with Allianz
        </Button>
        <template v-if="alternativeLogin || environment === 'development'">
          <div class="relative my-4">
            <a
              href="#"
              @click="showAlternativeLogin = !showAlternativeLogin"
              v-if="environment != 'development' && !showAlternativeLogin"
              class="block w-full text-xs underline">
              Alternative Login
            </a>
          </div>
          <template
            v-if="showAlternativeLogin || environment === 'development'">
            <FormField
              v-slot="{ componentField }"
              name="email">
              <FormItem class="mb-4">
                <FormLabel>Email</FormLabel>
                <FormControl>
                  <Input
                    type="email"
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
            <Button
              type="submit"
              class="w-full mt-4">
              Login
            </Button>
          </template>
        </template>
      </CardContent>
    </form>
    <div
      class="text-center text-[0.55rem] font-light text-gray-400 hover:text-gray-500 cursor-default print:hidden">
      <TooltipProvider v-if="environment === 'development'">
        <Tooltip>
          <TooltipTrigger>
            <div>
              <span
                :class="
                  version.frontendVersion != version.backendVersion
                    ? 'text-red-500'
                    : ''
                ">
                Version {{ version.backendVersion }}
              </span>
            </div>
          </TooltipTrigger>
          <TooltipContent>
            <p>
              Backend Version: {{ version.backendVersion }}
              <br />
              Frontend Version: {{ version.frontendVersion }}
              <br />
              Build: {{ version.build }}
            </p>
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
      <span
        v-else
        :title="version?.build || 'Unknown build'">
        Version {{ version?.backendVersion || 'Unknown version' }}
      </span>
    </div>
  </Card>
</template>

<script setup lang="ts">
import { toTypedSchema } from '@vee-validate/zod'
import { useForm } from 'vee-validate'
import { h, ref, onMounted } from 'vue'
import * as z from 'zod'
import { useToast } from './ui/toast'
import { useVersion } from '~/composables/useVersion'
import { useRuntimeConfig } from '#imports'

const { $auth } = useNuxtApp()
const { toast } = useToast()
const showAlternativeLogin = ref(false)
const version = useVersion()

const runtimeConfig = useRuntimeConfig()
const alternativeLogin = runtimeConfig.public.alternativeLogin
const environment = runtimeConfig.public.environment

const formSchema = toTypedSchema(
  z.object({
    email: z.string().min(2).email('This is not a valid email.').max(320),
    password: z.string().min(2).max(50)
  })
)

const form = useForm({
  validationSchema: formSchema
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

const loginWithAllianz = () => {
  window.location.href = '/api/auth/allianz'
}
</script>

<style scoped></style>
