<template>
  <form
    class="space-y-8 py-6 px-4"
    @submit="onSubmit">
    <!--   -->
    <FormField
      v-slot="{ componentField, value }"
      v-for="(field, index) in sliderFields"
      :name="field.key"
      :key="field.key">
      <FormItem class="space-y-1">
        <FormLabel>
          {{ field.label }}
          <span class="font-normal">{{ value?.[0] }}%</span>
        </FormLabel>
        <FormControl>
          <Slider
            :model-value="componentField.modelValue"
            :default-value="[20]"
            :max="100"
            :min="0"
            :step="1"
            :name="componentField.name"
            @pointerup="onSliderRelease"
            @update:model-value="(val) => updateSlider(field.key, val[0])"
            trackClass="h-4"
            :rangeClass="field.rangeClass" />
          <!-- Label Container -->
          <div class="relative w-full flex justify-between mt-2">
            <span
              v-for="n in labelSteps"
              :key="n"
              class="absolute text-xs text-gray-700 transform -translate-x-1/2"
              :style="{ left: `${(n / 100) * 100}%` }">
              {{ n }}
            </span>
          </div>
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>

    <div class="flex justify-between mb-2">
      <Button
        variant="secondary"
        type="button"
        @click="resetSliders">
        Reset
      </Button>
      <Button type="submit">Calculate</Button>
    </div>
    <Button
      type="submit"
      class="w-full bg-emerald-500"
      @click="saveValues">
      Save Scores
    </Button>
    <div></div>
  </form>
</template>

<script setup lang="ts">
import { toTypedSchema } from '@vee-validate/zod'
import { useForm } from 'vee-validate'
import * as z from 'zod'

const emit = defineEmits(['scoreSlidersChange', 'scoreValuesSave'])

const props = defineProps<{
  scoring: any
}>()

const sliderFields = [
  {
    key: 'similarity',
    label: 'Sentetic Similarity',
    rangeClass: 'bg-pink-500',
    chartColor: '#ec4899'
  },
  {
    key: 'intent',
    label: 'Intention Alignment',
    rangeClass: 'bg-orange-400',
    chartColor: '#fb923c'
  },
  {
    key: 'difficulty',
    label: 'Keyword Difficulty',
    rangeClass: 'bg-sky-500',
    chartColor: '#0ea5e9'
  },
  {
    key: 'volume',
    label: 'Search Volume',
    rangeClass: 'bg-purple-500',
    chartColor: '#a855f7'
  },
  {
    key: 'gap',
    label: 'Competitor Gap',
    rangeClass: 'bg-emerald-500',
    chartColor: '#10b981'
  }
]

const schemaObject = Object.fromEntries(
  sliderFields.map(({ key }) => [key, z.array(z.number().min(0).max(100))])
)

const formSchema = toTypedSchema(z.object(schemaObject))

// const chartData = computed(() => {
//   return Object.fromEntries(
//     sliderFields.map(({ key }) => [key, form.values[key][0]])
//   )
// })

const initialValues = {
  intent: [Math.round(props.scoring.weights[0] * 100)],
  volume: [Math.round(props.scoring.weights[1] * 100)],
  gap: [Math.round(props.scoring.weights[2] * 100)],
  similarity: [Math.round(props.scoring.weights[3] * 100)],
  difficulty: [Math.round(props.scoring.weights[4] * 100)]
}

const form = useForm({
  validationSchema: formSchema,
  initialValues: initialValues
})

// Define label steps dynamically (e.g., every 10 units)
const labelSteps = computed(() => {
  const stepSize = 25
  return Array.from({ length: 5 }, (_, i) => i * stepSize)
})

// let inputHistory = sliderFields.map((a, e) => {
//   return a.key
// })

// Dynamically adjust slider values
const updateSlider = (field, value) => {
  // if (field != inputHistory[0]) {
  //   inputHistory = [field, ...inputHistory.filter((item) => item !== field)]
  // }

  // let change = form.values[field][0] - value

  // let lastIndex = inputHistory.length - 1

  // while (change !== 0) {
  //   if (
  //     form.values[inputHistory[lastIndex]][0] + change >= 0 &&
  //     form.values[inputHistory[lastIndex]][0] + change <= 100
  //   ) {
  //     form.setFieldValue(inputHistory[lastIndex], [
  //       form.values[inputHistory[lastIndex]][0] + change
  //     ])
  //     change = 0
  //   } else if (
  //     form.values[inputHistory[lastIndex]][0] === 0 ||
  //     form.values[inputHistory[lastIndex]][0] === 100
  //   ) {
  //     lastIndex--
  //   } else if (form.values[inputHistory[lastIndex]][0] + change > 100) {
  //     change = form.values[inputHistory[lastIndex]][0] + change - 100
  //     form.setFieldValue(inputHistory[lastIndex], [100])
  //   } else if (form.values[inputHistory[lastIndex]][0] + change < 0) {
  //     change = form.values[inputHistory[lastIndex]][0] + change
  //     form.setFieldValue(inputHistory[lastIndex], [0])
  //   }
  // }

  form.setFieldValue(field, [value])
}

const onSubmit = form.handleSubmit((values) => {
  emit('scoreSlidersChange', form.values)
})

const resetSliders = () => {
  console.log(props)
  // intent, volume, gap, similarity, difficulty
  form.setFieldValue('intent', [Math.round(props.scoring.defaults[0] * 100)])
  form.setFieldValue('volume', [Math.round(props.scoring.defaults[1] * 100)])
  form.setFieldValue('gap', [Math.round(props.scoring.defaults[2] * 100)])
  form.setFieldValue('similarity', [
    Math.round(props.scoring.defaults[3] * 100)
  ])
  form.setFieldValue('difficulty', [
    Math.round(props.scoring.defaults[4] * 100)
  ])
}

const saveValues = () => {
  emit('scoreValuesSave', form.values)
}
</script>
