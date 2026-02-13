<template>
  <Popover>
    <PopoverTrigger as-child>
      <Button
        variant="ghost"
        class="p-0"
        aria-label="Keyword info">
        <div v-if="suggestion.status === 'processing'">
          <LucideLoader class="w-4 h-4 animate-spin text-muted-foreground" />
        </div>
        <div
          class="flex flex-col gap-0.5"
          v-else>
          <div
            class="w-3 h-[3px] rounded"
            :class="getButtonColorClass(suggestion.rankability_label)"
            title="Rankability: {{ suggestion.rankability_label }}"></div>
          <div
            class="w-3 h-[3px] rounded"
            :class="getButtonColorClass(suggestion.opportunity_label)"
            title="Opportunity: {{ suggestion.opportunity_label }}"></div>
          <div
            class="w-3 h-[3px] rounded"
            :class="getButtonColorClass(suggestion.strategic_fit_label)"
            title="Strategic Fit: {{ suggestion.strategic_fit_label }}"></div>
        </div>
      </Button>
    </PopoverTrigger>
    <PopoverContent
      :side="'left'"
      class="rounded-md border outline-hidden w-[320px] p-0 shadow-xl">
      <div class="space-y-0">
        <div class="bg-white px-3 pt-4 pb-4 relative">
          <h3 class="text-base font-semibold text-foreground mb-4 text-center">
            {{ suggestion.keyword }}
          </h3>
          <div class="flex items-center justify-between gap-1 px-1">
            <div class="flex flex-col items-center flex-1">
              <span
                class="text-2xl font-semibold mb-0.5"
                :class="getScoreInfo(suggestion.score * 100).color">
                {{ Math.round(suggestion.score * 100) }}
              </span>
              <span
                class="text-[10px] text-muted-foreground uppercase tracking-wide">
                SCORE
              </span>
            </div>
            <div class="flex flex-col items-center flex-1">
              <span class="text-2xl font-semibold text-foreground mb-0.5">
                {{ suggestion.count }}
              </span>
              <span
                class="text-[10px] text-muted-foreground uppercase tracking-wide">
                CURRENT USAGE
              </span>
            </div>
            <div class="flex flex-col items-center flex-1">
              <span class="text-2xl font-semibold text-foreground mb-0.5">
                {{ suggestion.recomendedKeywordCount }}
              </span>
              <span
                class="text-[10px] text-muted-foreground uppercase tracking-wide">
                AVG USAGE
              </span>
            </div>
          </div>
        </div>
      </div>
      <div class="p-4 space-y-1">
        <div class="space-y-3 max-h-[360px] overflow-y-auto">
          <div>
            <div class="flex items-center justify-between hover:bg-muted/30">
              <div class="flex items-center gap-1 flex-1">
                <h4 class="text-sm font-semibold text-foreground">
                  Rankability
                </h4>
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <span class="text-muted-foreground cursor-help">
                        <LucideInfo class="w-3.5 h-3.5" />
                      </span>
                    </TooltipTrigger>
                    <TooltipContent class="max-w-[240px]">
                      <p>
                        How easy it is for this keyword to rank with your
                        current setup. Combines similarity, intent, keyword
                        difficulty and competitor gap, based on your global
                        weights.
                      </p>
                      <TooltipArrow
                        class="fill-primary"
                        :width="8" />
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <span
                class="px-2 py-0.5 rounded text-xs font-medium border w-[46px] flex items-center justify-center"
                :class="getScoreClass(suggestion.rankability_label)">
                {{ getScoreLabel(suggestion.rankability_label) }}
              </span>
            </div>
            <div>
              <span class="text-sm text-muted-foreground">
                {{
                  suggestion.rankability_label === 'High' ? '🚀 Quick win' : ''
                }}
                {{
                  suggestion.rankability_label === 'Medium' ? '🌤️ Moderate' : ''
                }}
                {{
                  suggestion.rankability_label === 'Low' ? '🥊 Competitive' : ''
                }}
              </span>
            </div>
          </div>
          <div>
            <div class="flex items-center justify-between hover:bg-muted/30">
              <div class="flex items-center gap-1 flex-1">
                <h4 class="text-sm font-semibold text-foreground">
                  Opportunity
                </h4>
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <span class="text-muted-foreground cursor-help">
                        <LucideInfo class="w-3.5 h-3.5" />
                      </span>
                    </TooltipTrigger>
                    <TooltipContent class="max-w-[240px]">
                      <p>
                        How big the potential payoff is if you rank for this
                        keyword. Uses search volume, similarity, intent and
                        competitor gap, based on your global weights.
                      </p>
                      <TooltipArrow
                        class="fill-primary"
                        :width="8" />
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <span
                class="px-2 py-0.5 rounded text-xs font-medium border w-[46px] flex items-center justify-center"
                :class="getScoreClass(suggestion.opportunity_label)">
                {{ getScoreLabel(suggestion.opportunity_label) }}
              </span>
            </div>
            <div>
              <span class="text-sm text-muted-foreground">
                {{
                  suggestion.opportunity_label === 'High'
                    ? '🎯 High-impact'
                    : ''
                }}
                {{
                  suggestion.opportunity_label === 'Medium'
                    ? '📌 Good supporting keyword'
                    : ''
                }}
                {{
                  suggestion.opportunity_label === 'Low'
                    ? '🌱 Niche keyword'
                    : ''
                }}
              </span>
            </div>
          </div>
          <div>
            <div class="flex items-center justify-between hover:bg-muted/30">
              <div class="flex items-center gap-1 flex-1">
                <h4 class="text-sm font-semibold text-foreground">
                  Strategic fit
                </h4>
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <span class="text-muted-foreground cursor-help">
                        <LucideInfo class="w-3.5 h-3.5" />
                      </span>
                    </TooltipTrigger>
                    <TooltipContent class="max-w-[240px]">
                      <p>
                        How well this keyword belongs on this specific page
                        instead of another. Uses similarity and intent, based on
                        your global weights.
                      </p>
                      <TooltipArrow
                        class="fill-primary"
                        :width="8" />
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <span
                class="px-2 py-0.5 rounded text-xs font-medium border w-[46px] flex items-center justify-center"
                :class="getScoreClass(suggestion.strategic_fit_label)">
                {{ getScoreLabel(suggestion.strategic_fit_label) }}
              </span>
            </div>
            <div>
              <span class="text-sm text-muted-foreground">
                {{
                  suggestion.strategic_fit_label === 'High'
                    ? '🏆 Core keyword'
                    : ''
                }}
                {{
                  suggestion.strategic_fit_label === 'Medium'
                    ? '🤝 Supporting keyword'
                    : ''
                }}
                {{
                  suggestion.strategic_fit_label === 'Low'
                    ? '🔄 Consider another page'
                    : ''
                }}
              </span>
            </div>
          </div>
        </div>
        <div class="border-t border-border mt-4"></div>
        <Accordion
          type="single"
          collapsible
          default-value="score-breakdown"
          class="border-0 mb-0">
          <AccordionItem
            value="score-breakdown"
            class="border-0">
            <AccordionTrigger
              class="px-0 py-1.5 rounded-md hover:bg-accent text-xs font-semibold text-foreground">
              <p class="text-xs font-semibold text-foreground">
                Score Breakdown
              </p>
            </AccordionTrigger>
            <AccordionContent class="space-y-1 pt-1 pb-0 px-0 border-0">
              <div class="space-y-1">
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Similarity:</span>
                  <span class="font-medium text-muted-foreground">
                    {{ Math.round(suggestion.cosine_similarity * 100) }}% •
                    {{ Math.round(scoring.weights[3] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Intent:</span>
                  <span class="font-medium text-muted-foreground gap-1">
                    <template
                      v-for="intent in suggestion.intents"
                      :key="intent">
                      {{
                        intentTitleObject[
                          intent as keyof typeof intentTitleObject
                        ] ?? intent
                      }}
                      •
                    </template>
                    {{ Math.round(scoring.weights[0] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Difficulty:</span>
                  <span
                    class="flex items-center font-medium text-muted-foreground gap-1">
                    <template
                      v-if="
                        suggestion.kd !== null && suggestion.kd !== undefined
                      ">
                      {{ Math.round(suggestion.kd) }}%
                    </template>
                    <TooltipProvider v-else>
                      <Tooltip>
                        <TooltipTrigger as-child>
                          <div
                            class="inline justify-center cursor-help text-base">
                            <LucideMinus
                              class="w-4 h-4"
                              :strokeWidth="1" />
                          </div>
                        </TooltipTrigger>
                        <TooltipContent>
                          <p>This data is not available.</p>
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>
                    • {{ Math.round(scoring.weights[4] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Volume:</span>
                  <span
                    class="flex items-center font-medium text-muted-foreground gap-1">
                    <template
                      v-if="
                        suggestion.volume !== null &&
                        suggestion.volume !== undefined
                      ">
                      {{ formatAbbreviatedNumber(suggestion.volume) }}
                    </template>
                    <TooltipProvider v-else>
                      <Tooltip>
                        <TooltipTrigger as-child>
                          <div class="inline-block cursor-help text-base">
                            <LucideMinus
                              class="w-4 h-4"
                              :strokeWidth="1" />
                          </div>
                        </TooltipTrigger>
                        <TooltipContent>
                          <p>This data is not available.</p>
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>
                    • {{ Math.round(scoring.weights[1] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Competitor Gap:</span>
                  <span class="font-medium text-muted-foreground">
                    {{ suggestion.gap ? 'High' : 'Low' }} •
                    {{ Math.round(scoring.weights[2] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
              </div>
              <div class="space-y-0">
                <p class="text-[10px] text-muted-foreground">
                  Score is calculated based on weighted factors
                </p>
                <p class="text-[10px] text-muted-foreground">
                  <sup>*</sup>
                  Weight in score calculation
                </p>
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>
    </PopoverContent>
  </Popover>
</template>

<script setup lang="ts">
import { LucideInfo, LucideLoader, LucideMinus } from 'lucide-vue-next'
import { getScoreInfo } from '~/utils/metricUtils'
type MetricLevel = 'High' | 'Medium' | 'Low' | 'Unknown'

const { suggestion, scoring } = defineProps(['suggestion', 'scoring'])

const intentTitleObject = {
  I: 'Informational',
  N: 'Navigational',
  T: 'Transactional',
  C: 'Commercial'
}

const getScoreClass = (score: string) => {
  if (score === 'High') return 'text-green-600 bg-green-50 border-green-200'
  if (score === 'Medium')
    return 'text-yellow-600 bg-yellow-50 border-yellow-200'
  if (score === 'Low') return 'text-red-600 bg-red-50 border-red-200'
  return 'text-gray-600 bg-gray-50 border-gray-200'
}

const getScoreLabel = (score: string) => {
  return score === 'Medium' ? 'Med' : score
}

const getButtonColorClass = (level: MetricLevel) => {
  if (level === 'High') return 'bg-emerald-500'
  if (level === 'Medium') return 'bg-amber-500'
  if (level === 'Low') return 'bg-red-500'
  return 'bg-gray-500' // Low
}
</script>
