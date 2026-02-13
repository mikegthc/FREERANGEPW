<template>
  <div class="flex gap-1 text-center">
    <TooltipProvider
      v-for="(intent, index) in intents"
      :key="index">
      <Tooltip>
        <TooltipTrigger as-child>
          <div
            class="uppercase px-1 rounded-full w-4 h-4 text-center cursor-default"
            :class="intentClass(intent)"
            :aria-label="`Intent: ${tooltipTitle(intent)}`">
            {{ intent }}
          </div>
        </TooltipTrigger>
        <TooltipContent
          class="py-2 px-3"
          :side="'top'">
          <p>
            <strong>{{ tooltipTitle(intent) }}</strong>
            <br />
            {{ tooltipText(intent) }}
          </p>
          <TooltipArrow
            class="fill-black"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup lang="ts">
const { intents } = defineProps(['intents'])

const intentClassObject = {
  I: 'bg-blue-200 text-blue-900',
  N: 'bg-purple-200 text-purple-900',
  T: 'bg-green-200 text-green-900',
  C: 'bg-yellow-200 text-yellow-900'
}

const intentTitleObject = {
  I: 'Informational',
  N: 'Navigational',
  T: 'Transactional',
  C: 'Commercial'
}

const intentContentObject = {
  I: 'The user wants to find an answer to a specific question.',
  N: 'The user wants to find a specific page or site.',
  T: 'The user wants to complete an action (conversion).',
  C: 'The user wants to investigate brands or services.'
}

const intentClass = (intent: keyof typeof intentClassObject) =>
  intentClassObject[intent] ?? ''

const tooltipTitle = (intent: keyof typeof intentTitleObject) =>
  intentTitleObject[intent] ?? ''

const tooltipText = (intent: keyof typeof intentContentObject) =>
  intentContentObject[intent] ?? ''
</script>

<style scoped></style>
