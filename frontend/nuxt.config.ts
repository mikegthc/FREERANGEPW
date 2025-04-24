import nuxt from 'reka-ui/nuxt'

// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  modules: [
    '@nuxtjs/tailwindcss',
    'shadcn-nuxt',
    'nuxt-anchorscroll',
    '@pinia/nuxt',
    '@nuxtjs/color-mode'
  ],
  colorMode: {
    preference: 'system', // default value of $colorMode.preference
    fallback: 'light', // fallback value if not system preference found
    hid: 'nuxt-color-mode-script',
    globalName: '__NUXT_COLOR_MODE__',
    componentName: 'ColorScheme',
    classPrefix: '',
    classSuffix: '',
    storageKey: 'nuxt-color-mode'
  },
  css: ['~/assets/css/main.scss'],
  app: {
    head: {
      htmlAttrs: {
        lang: 'en'
      },
      title: 'Allianz SEO Brief'
    }
  },
  ssr: false,
  shadcn: {
    /**
     * Prefix for all the imported component
     */
    prefix: '',
    /**
     * Directory that the component lives in.
     * @default "./components/ui"
     */
    componentDir: './components/ui'
  },

  runtimeConfig: {
    apiUrl: process.env.API_URL, // keeping for backward compatibility

    public: {
      backendUrl: process.env.BACKEND_URL || 'http://localhost:8000',
      alternativeLogin: process.env.NUXT_PUBLIC_ALTERNATIVE_LOGIN || 'true',
      environment: process.env.APP_ENV || 'production'
    }
  },
  devtools: { enabled: true },
  compatibilityDate: '2024-04-03'
})
