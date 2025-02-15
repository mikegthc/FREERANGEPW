// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  modules: [
    '@nuxtjs/tailwindcss',
    'shadcn-nuxt',
    'nuxt-anchorscroll',
    '@pinia/nuxt'
  ],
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
    public: {
      API_URL: process.env.API_URL
    }
  },
  devtools: { enabled: true },
  compatibilityDate: '2024-04-03'
})
