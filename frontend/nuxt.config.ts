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
    preference: process.env.DEFAULT_THEME || 'light', // default value of $colorMode.preference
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
      title: 'Allianz SEO Brief',
      meta: [
        { charset: 'utf-8' },
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        {
          name: 'description',
          content:
            'Professional SEO analysis and content optimization platform. Comprehensive keyword research, competitor analysis, and performance insights for digital marketing success.'
        }
      ],
      link: [
        {
          rel: 'stylesheet',
          href: 'https://cdn.jsdelivr.net/gh/lipis/flag-icons@6.11.0/css/flag-icons.min.css'
        }
      ]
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
    backendUrl: process.env.BACKEND_URL || 'http://localhost:8000',
    public: {
      environment: process.env.APP_ENV || 'production',
      alternativeLogin: process.env.NUXT_PUBLIC_ALTERNATIVE_LOGIN || 'true',
      enableThemeSwitch: process.env.ENABLE_THEME_SWITCH === 'true' ? true : false
    }
  },
  devtools: { enabled: true },
  compatibilityDate: '2024-04-03'
})
