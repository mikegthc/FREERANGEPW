<template>
  <Popover>
    <PopoverTrigger as-child>
      <Button
        variant="ghost"
        class="p-0">
        <div class="flex flex-col gap-0.5">
          <div
            class="w-3 h-[3px] rounded bg-amber-500"
            title="Rankability: Medium"></div>
          <div
            class="w-3 h-[3px] rounded bg-amber-500"
            title="Opportunity: Medium"></div>
          <div
            class="w-3 h-[3px] rounded bg-red-500"
            title="Strategic Fit: Low"></div>
        </div>
      </Button>
    </PopoverTrigger>
    <PopoverContent
      :side="'left'"
      class="rounded-md border outline-hidden w-[320px] p-0 shadow-xl">
      <div class="space-y-0">
        <div class="bg-white px-3 pt-4 pb-4 relative">
          <h3 class="text-base font-semibold text-foreground mb-4 text-center">
            elektrofahrzeug versicherung
          </h3>
          <div class="flex items-center justify-between gap-1 px-1">
            <div class="flex flex-col items-center flex-1">
              <span
                class="text-2xl font-semibold mb-0.5"
                :class="getScoreInfo(20).color">
                79
              </span>
              <span
                class="text-[10px] text-muted-foreground uppercase tracking-wide">
                SCORE
              </span>
            </div>
            <div class="flex flex-col items-center flex-1">
              <span class="text-2xl font-semibold text-foreground mb-0.5">
                0
              </span>
              <span
                class="text-[10px] text-muted-foreground uppercase tracking-wide">
                CURRENT USAGE
              </span>
            </div>
            <div class="flex flex-col items-center flex-1">
              <span class="text-2xl font-semibold text-foreground mb-0.5">
                6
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
                      <div>
                        <LucideInfo
                          class="w-3.5 h-3.5 text-muted-foreground cursor-pointer" />
                      </div>
                    </TooltipTrigger>
                    <TooltipContent class="max-w-[240px]">
                      <p>
                        How easy it is for this keyword to rank with your
                        current setup. Combines similarity, intent, keyword
                        difficulty and competitor gap, based on your global
                        weights.
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <span
                class="px-2 py-0.5 rounded text-xs font-medium border w-[46px] flex items-center justify-center text-green-600 bg-green-50 border-green-200">
                High
              </span>
            </div>
            <div>
              <span class="text-sm text-muted-foreground">🚀 Quick win</span>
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
                      <div>
                        <LucideInfo
                          class="w-3.5 h-3.5 text-muted-foreground cursor-pointer" />
                      </div>
                    </TooltipTrigger>
                    <TooltipContent class="max-w-[240px]">
                      <p>
                        How big the potential payoff is if you rank for this
                        keyword. Uses search volume, similarity, intent and
                        competitor gap, based on your global weights.
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <span
                class="px-2 py-0.5 rounded text-xs font-medium border w-[46px] flex items-center justify-center text-green-600 bg-green-50 border-green-200">
                High
              </span>
            </div>
            <div>
              <span class="text-sm text-muted-foreground">🎯 High-impact</span>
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
                      <div>
                        <LucideInfo
                          class="w-3.5 h-3.5 text-muted-foreground cursor-pointer" />
                      </div>
                    </TooltipTrigger>
                    <TooltipContent class="max-w-[240px]">
                      <p>
                        How well this keyword belongs on this specific page
                        instead of another. Uses similarity and intent, based on
                        your global weights.
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <span
                class="px-2 py-0.5 rounded text-xs font-medium border w-[46px] flex items-center justify-center text-red-600 bg-red-50 border-red-200">
                Low
              </span>
            </div>
            <div>
              <span class="text-sm text-muted-foreground">
                🔄 Consider another page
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
                    {{ Math.round(keyword.cosine_similarity * 100) }}% •
                    {{ Math.round(scoring.weights[3] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Intent:</span>
                  <span class="font-medium text-muted-foreground">
                    <template
                      v-for="intent in keyword.intents"
                      :key="intent">
                      {{ intentTitleObject[intent] ?? intent }} •
                    </template>
                    {{ Math.round(scoring.weights[0] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Difficulty:</span>
                  <span class="font-medium text-muted-foreground">
                    {{ Math.round(keyword.kd) }}% •
                    {{ Math.round(scoring.weights[4] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Volume:</span>
                  <span class="font-medium text-muted-foreground">
                    {{ formatAbbreviatedNumber(keyword.volume) }} •
                    {{ Math.round(scoring.weights[1] * 100) }}%
                    <sup>*</sup>
                  </span>
                </div>
                <div class="flex justify-between text-xs">
                  <span class="text-foreground">Competitor Gap:</span>
                  <span class="font-medium text-muted-foreground">
                    {{ keyword.gap ? 'High' : 'Low' }} •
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
import { LucideInfo } from 'lucide-vue-next'
import { getScoreInfo } from '~/utils/metricUtils'

const { keyword, scoring } = defineProps(['keyword', 'scoring'])

console.log(keyword)

const intentTitleObject = {
  I: 'Informational',
  N: 'Navigational',
  T: 'Transactional',
  C: 'Commercial'
}
</script>
