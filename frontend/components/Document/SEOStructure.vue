<template>
  <DocumentSection
    title="SEO Structure"
    id="document_seo_structure"
    v-show="previewState || mode === 'edit'">
    <template v-slot:icon>
      <LucideShapes
        :stroke-width="1"
        :size="16" />
    </template>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="!loading && data">
      <DocumentEditSection
        v-if="data && data.section_text"
        :section-title="'Section'"
        :editText="data.section_text.trim()"
        section="seo_structure"
        :preview-state="previewState"
        @update:preview-state="updatePreviewState"
        :mode="mode" />

      <div
        class="color-bg my-8 rounded-xl"
        id="document_seo_structure_meta"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="seo-meta">
          <AccordionItem value="seo-meta">
            <AccordionTrigger class="">Meta</AccordionTrigger>
            <AccordionContent>
              <Table>
                <TableBody>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">Title</TableHead>
                    <TableCell>{{ data.meta.title || '-' }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      Description
                    </TableHead>
                    <TableCell>{{ data.meta.description || '-' }}</TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>

      <div
        class="color-bg my-8 rounded-xl"
        id="document_seo_structure_headlines"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="seo-headlines">
          <AccordionItem value="seo-headlines">
            <AccordionTrigger class="">Headlines</AccordionTrigger>
            <AccordionContent>
              <div class="grid grid-cols-6 mb-5">
                <div
                  class="border flex flex-col items-center p-4 font-medium rounded-l-lg">
                  <span class="color-text-success">H1</span>
                  <span>{{ h1count }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span class="color-text-warning">H2</span>
                  <span>{{ h2count }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span class="color-text-info">H3</span>
                  <span>{{ h3count }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span class="color-text-muted">H4</span>
                  <span>{{ h4count }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span class="color-text-muted">H5</span>
                  <span>{{ h5count }}</span>
                </div>
                <div
                  class="border flex flex-col items-center p-4 font-medium rounded-r-lg">
                  <span class="color-text-muted">H6</span>
                  <span>{{ h6count }}</span>
                </div>
              </div>

              <div class="p-3">
                <SeoStuctureHeadlineItem
                  :headline="headline"
                  v-for="(headline, index) in data.headlines"
                  :key="index" />
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>

      <div
        class="color-bg my-8 rounded-xl"
        id="document_seo_structure_indexability"
        v-if="false"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="seo-indexablility">
          <AccordionItem value="seo-indexablility">
            <AccordionTrigger class="">Indexability</AccordionTrigger>
            <AccordionContent>
              <Table>
                <TableBody>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      Canonical URL
                    </TableHead>
                    <TableCell>
                      {{ data.indexability.canonical_url || '-' }}
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      Robots.txt
                    </TableHead>
                    <TableCell>
                      {{ data.indexability.robots_txt || '-' }}
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      Robots Meta Tag
                    </TableHead>
                    <TableCell>
                      {{ data.indexability.robots_meta_tag || '-' }}
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      X-Robots-Tag HTTP
                    </TableHead>
                    <TableCell>
                      {{ data.indexability.x_robots_tag || '-' }}
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      Sitemaps
                    </TableHead>
                    <TableCell>
                      <div
                        v-for="(sitemap, index) in data.indexability.sitemaps"
                        v-if="data.indexability.sitemaps.length > 0"
                        :key="index">
                        {{ sitemap }}
                      </div>
                      <div v-else>-</div>
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>

      <div
        class="color-bg my-8 rounded-xl"
        id="document_seo_structure_social"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="seo-social">
          <AccordionItem value="seo-social">
            <AccordionTrigger class="">Social</AccordionTrigger>
            <AccordionContent>
              <div class="font-semibold mb-4">Open graph tags</div>
              <Table>
                <TableBody>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      og:title
                    </TableHead>
                    <TableCell>{{ data.social.og_title || '-' }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">og:type</TableHead>
                    <TableCell>{{ data.social.og_type || '-' }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      og:image
                    </TableHead>
                    <TableCell>
                      {{ data.social.og_image || '-' }}
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">og:url</TableHead>
                    <TableCell>{{ data.social.og_url || '-' }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      og:description
                    </TableHead>
                    <TableCell>
                      {{ data.social.og_description || '-' }}
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44 color-text-muted">
                      og:site_name
                    </TableHead>
                    <TableCell>{{ data.social.og_site_name || '-' }}</TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>

      <div
        class="color-bg my-8 rounded-xl"
        id="document_seo_structure_images"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="seo-images">
          <AccordionItem value="seo-images">
            <AccordionTrigger class="">Images</AccordionTrigger>
            <AccordionContent>
              <div class="grid grid-cols-3">
                <div
                  class="border flex flex-col items-center p-4 font-medium rounded-l-lg">
                  <span>Total</span>
                  <span>{{ imgTotal }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span>Without Alt</span>
                  <span class="color-text-warning">{{ imgNoAlt }}</span>
                </div>
                <div
                  class="border flex flex-col items-center p-4 font-medium rounded-r-lg">
                  <span>Without Title</span>
                  <span class="color-text-warning">{{ imgNoTitle }}</span>
                </div>
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>

      <div
        class="color-bg rounded-xl"
        id="document_seo_structure_links"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="seo-links">
          <AccordionItem value="seo-links">
            <AccordionTrigger class="">Links</AccordionTrigger>
            <AccordionContent>
              <div class="grid grid-cols-4">
                <div
                  class="border flex flex-col items-center p-4 font-medium rounded-l-lg">
                  <span>Total</span>
                  <span>{{ linksTotal }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span>Internal</span>
                  <span>{{ linksInternal }}</span>
                </div>
                <div class="border flex flex-col items-center p-4 font-medium">
                  <span>External</span>
                  <span>{{ linksExternal }}</span>
                </div>
                <div
                  class="border flex flex-col items-center p-4 font-medium rounded-r-lg">
                  <span>Without Title</span>
                  <span class="color-text-warning">-</span>
                </div>
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>
    </div>
    <DocumentSectionLoader
      v-if="loading"
      title="SEO Structure is loading... " />
  </DocumentSection>
</template>

<script lang="ts" setup>
import { LucideShapes } from 'lucide-vue-next'
import SeoStuctureHeadlineItem from './SeoStuctureHeadlineItem.vue'

const props = defineProps<{
  data: DocumentSEOStructure | null
  documentId: string
  loading: boolean
  mode: string
}>()

const mode = computed(() => props.mode)

const previewState = ref(props.data?.display ?? false)

watch(
  props,
  async (newProps) => {
    if (newProps.data && newProps.data.display) {
      previewState.value = newProps.data.display
    }
  },
  { once: true }
)

const updatePreviewState = (newState: boolean) => {
  previewState.value = newState
}

const h1count = computed(() => {
  return props.data?.headlines.filter((headline) => headline.type === 'h1')
    .length
})

const h2count = computed(() => {
  return props.data?.headlines.filter((headline) => headline.type === 'h2')
    .length
})

const h3count = computed(() => {
  return props.data?.headlines.filter((headline) => headline.type === 'h3')
    .length
})

const h4count = computed(() => {
  return props.data?.headlines.filter((headline) => headline.type === 'h4')
    .length
})

const h5count = computed(() => {
  return props.data?.headlines.filter((headline) => headline.type === 'h5')
    .length
})

const h6count = computed(() => {
  return props.data?.headlines.filter((headline) => headline.type === 'h6')
    .length
})

const imgTotal = computed(() => {
  return props.data?.images.length
})

const imgNoAlt = computed(() => {
  return props.data?.images.filter((image) => image.alt === '').length
})

const imgNoTitle = computed(() => {
  return props.data?.images.filter((image) => image.title === '').length
})

const linksTotal = computed(() => {
  return (
    (props.data?.internal_links.length ?? 0) +
    (props.data?.external_links.length ?? 0)
  )
})

const linksInternal = computed(() => {
  return props.data?.internal_links.length
})

const linksExternal = computed(() => {
  return props.data?.external_links.length
})

// const linksNoTitle = computed(() => {
//   return props.data.links.filter((link) => link.title === '').length
// })
</script>

<style></style>
