<template>
  <div class="space-y-6">
    <div class="space-y-3">
      <div class="flex items-center gap-2 text-gray-700">
        <LucideLink2 class="w-4 h-4" />
        <span class="text-sm">Share via Link</span>
      </div>
      <div class="flex gap-2 items-center">
        <input
          data-slot="input"
          class="file:text-foreground placeholder:text-muted-foreground selection:bg-primary selection:text-primary-foreground dark:bg-input/30 border-input flex w-full min-w-0 rounded-input border px-3 py-1 transition-[color,box-shadow] outline-none file:inline-flex file:h-7 file:border-0 file:bg-transparent file:text-sm file:font-medium disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 md:text-sm shadow-xs focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive flex-1 bg-gray-50 text-sm h-9"
          readonly
          :value="shareLink" />
        <button
          data-slot="button"
          @click="copyToClipboard(shareLink)"
          class="inline-flex items-center justify-center whitespace-nowrap rounded-button text-sm font-medium transition-all disabled:pointer-events-none disabled:opacity-50 [&amp;_svg]:pointer-events-none [&amp;_svg:not([class*='size-'])]:size-4 shrink-0 [&amp;_svg]:shrink-0 outline-none focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive shadow-xs border border-input bg-background text-foreground hover:bg-accent hover:text-accent-foreground dark:bg-input/30 dark:border-input dark:hover:bg-input/50 px-4 py-2 has-[&gt;svg]:px-3 gap-2 min-w-[100px] h-9">
          <LucideCopy class="w-4 h-4" />
          Copy
        </button>
      </div>
    </div>
    <div class="space-y-3">
      <div class="flex items-center gap-2 text-gray-700">
        <LucideMail class="w-4 h-4" />
        <span class="text-sm">Invite via Email</span>
      </div>
      <div class="space-y-2">
        <form
          @submit.prevent="emailFormSubmit"
          class="flex gap-2 items-center">
          <input
            data-slot="input"
            type="email"
            class="file:text-foreground placeholder:text-muted-foreground selection:bg-primary selection:text-primary-foreground dark:bg-input/30 border-input flex w-full min-w-0 rounded-input border px-3 py-1 text-base bg-input-background transition-[color,box-shadow] outline-none file:inline-flex file:h-7 file:border-0 file:bg-transparent file:text-sm file:font-medium disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 md:text-sm shadow-xs focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive flex-1 h-9"
            placeholder="Enter email address"
            v-model="emailText"
            value="" />
          <button
            data-slot="button"
            :disabled="shareLoading || shareSuccess"
            type="submit"
            class="inline-flex items-center justify-center whitespace-nowrap rounded-button text-sm font-medium transition-all disabled:pointer-events-none disabled:opacity-50 [&amp;_svg]:pointer-events-none [&amp;_svg:not([class*='size-'])]:size-4 shrink-0 [&amp;_svg]:shrink-0 outline-none focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive shadow-xs bg-primary text-primary-foreground hover:bg-primary/90 px-4 py-2 has-[&gt;svg]:px-3 min-w-[100px] h-9 gap-2">
            <template v-if="shareLoading">
              <LucideLoader2 class="w-4 h-4 animate-spin" />
              <span>Inviting...</span>
            </template>
            <template v-if="shareSuccess">
              <LucideCheck class="w-4 h-4" />
              <span>Invited</span>
            </template>
            <template v-else>
              <span>Invite</span>
            </template>
          </button>
        </form>
      </div>
    </div>
    <div class="space-y-2">
      <div class="flex items-center justify-between">
        <span class="text-sm text-gray-700">
          Shared with ({{ sharedDocuments.length }})
        </span>
      </div>
      <div class="space-y-1 max-h-[200px] overflow-y-auto">
        <div
          v-for="(sharedDocument, sharedDocumentIndex) in sharedDocuments"
          :key="sharedDocument.id"
          class="flex items-center justify-between gap-3 px-3 py-2 bg-gray-50 rounded-md">
          <div class="flex-1 min-w-0">
            <div class="text-sm text-gray-900 truncate">
              {{ sharedDocument.email }}
            </div>
            <div class="text-xs text-gray-500">
              Invited on {{ formatDate(sharedDocument.created_at) }}
            </div>
          </div>
          <button
            data-slot="button"
            class="inline-flex items-center justify-center whitespace-nowrap rounded-button transition-all disabled:pointer-events-none disabled:opacity-50 [&amp;_svg]:pointer-events-none [&amp;_svg:not([class*='size-'])]:size-4 [&amp;_svg]:shrink-0 outline-none focus-visible:border-ring focus-visible:ring-ring/50 focus-visible:ring-[3px] aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive shadow-xs text-primary underline-offset-4 hover:underline rounded-button has-[&gt;svg]:px-2.5 text-xs font-normal h-auto px-0 shrink-0 gap-1.5 cursor-pointer"
            @click="resendInvite(sharedDocument.email, sharedDocument.id)"
            :disabled="
              resendInviteLoadingIndex === sharedDocument.id ||
              resendInviteSuccessIndex === sharedDocument.id
            ">
            <template v-if="resendInviteLoadingIndex === sharedDocument.id">
              <LucideLoader2 class="w-4 h-4 animate-spin" />
              <span>Resending...</span>
            </template>
            <template v-if="resendInviteSuccessIndex === sharedDocument.id">
              <LucideCheck class="w-4 h-4" />
              <span>Resent</span>
            </template>
            <template v-else>
              <span>Resend</span>
            </template>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideCheck,
  LucideCopy,
  LucideLink2,
  LucideLoader2,
  LucideMail
} from 'lucide-vue-next'
import { DocumentService } from '~/services/documentService'
import { useContentStore } from '~/store/content'
import { useToast } from '../ui/toast'
import type { SharedDocument } from '~/types/content'

const contentStore = useContentStore()

const { toast } = useToast()

const shareLoading = ref(false)
const shareSuccess = ref(false)

const emailText = ref('')

const emailFormSubmit = () => {
  inviteByEmail(emailText.value)
}

const inviteByEmail = async (email: string, sharedDocumentIndex?: number) => {
  if (!contentStore.document?.id) {
    return
  }

  const payload = {
    email: email,
    document_url: url.href
  }
  try {
    if (sharedDocumentIndex != undefined) {
      resendInviteLoadingIndex.value = sharedDocumentIndex
    } else {
      shareLoading.value = true
    }

    await DocumentService.shareContentDocument(
      contentStore.document?.id,
      payload
    )
    if (sharedDocumentIndex != undefined) {
      resendInviteLoadingIndex.value = null
      resendInviteSuccessIndex.value = sharedDocumentIndex
    } else {
      shareLoading.value = false
      shareSuccess.value = true
    }
    fetchSharedDocuments()
    setTimeout(() => {
      if (sharedDocumentIndex != undefined) {
        resendInviteLoadingIndex.value = null
        resendInviteSuccessIndex.value = null
      } else {
        shareLoading.value = false
        shareSuccess.value = false
        emailText.value = ''
      }
    }, 3000)
  } catch (error: any) {
    if (sharedDocumentIndex != undefined) {
      resendInviteLoadingIndex.value = null
      resendInviteSuccessIndex.value = null
    } else {
      shareLoading.value = false
      shareSuccess.value = false
    }
    toast({
      title: 'Error',
      description: error?.data?.detail || 'Failed to share document',
      variant: 'destructive'
    })
  }
}

const url = useRequestURL()

const shareLink = computed(() => {
  return url.href
})

const resendInvite = async (email: string, sharedDocumentIndex: number) => {
  console.log('resendInvite', email, sharedDocumentIndex)
  inviteByEmail(email, sharedDocumentIndex)
}

const sharedDocuments = ref<SharedDocument[]>([])

onMounted(() => {
  fetchSharedDocuments()
})

const resendInviteLoadingIndex = ref<number | null>(null)
const resendInviteSuccessIndex = ref<number | null>(null)

const fetchSharedDocuments = async () => {
  if (!contentStore.document?.id) {
    return
  }
  const data = await DocumentService.fetchSharedToContentDocument(
    contentStore.document?.id
  )
  sharedDocuments.value = data
}

const formatDate = (dateString: string): string => {
  if (!dateString) return ''

  try {
    const date = new Date(dateString)
    const months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec'
    ]

    const month = months[date.getMonth()]
    const day = date.getDate()
    const year = date.getFullYear()

    let hours = date.getHours()
    const minutes = date.getMinutes()
    const ampm = hours >= 12 ? 'PM' : 'AM'
    hours = hours % 12
    hours = hours ? hours : 12 // the hour '0' should be '12'
    const minutesStr = minutes < 10 ? `0${minutes}` : minutes

    return `${month} ${day}, ${year}, ${hours}:${minutesStr} ${ampm}`
  } catch (e) {
    return dateString
  }
}
</script>
