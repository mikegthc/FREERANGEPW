/**
 * Composable for managing page meta tags
 * Provides utilities for setting unique titles and descriptions for each page
 */

export interface MetaConfig {
    title: string
    description: string
}

export const useMeta = (config: MetaConfig) => {
    const route = useRoute()

    // Set page title
    const title = computed(() => {
        const baseTitle = 'Allianz SEO Brief'
        return config.title ? `${config.title} | ${baseTitle}` : baseTitle
    })

    // Set meta description
    const description = computed(
        () =>
            config.description ||
            'Professional SEO analysis and content optimization tools'
    )

    // Use Nuxt's useHead to set meta tags
    useHead({
        title: title.value,
        meta: [
            {
                name: 'description',
                content: description.value
            }
        ]
    })

    return {
        title,
        description
    }
}

/**
 * Utility function to generate meta config for document pages
 * Uses SEO structure data when available
 */
export const useDocumentMeta = (
    documentID: string | number,
    documentType?: 'brief' | 'content_optimization',
    documentData?: any,
) => {

    const documentTypeString = documentType === 'brief' ? 'SB' : 'CO'

    const documentTitle =
        `${getIDString(documentID.toString(), documentTypeString)}`

    let documentDescription = ''

    if (documentData) {
        documentDescription = `${documentType === 'brief' ? 'SEO Brief' : 'Content Optimization'} ${documentTitle} for ${documentData?.focus_keyword || 'document'} in ${documentData?.language || 'English'}. Comprehensive keyword research, competitor analysis, and performance insights.`
    } else {

    }



    const metaConfig: MetaConfig = {
        title: documentTitle,
        description: documentDescription
    }

    return useMeta(metaConfig)
}
