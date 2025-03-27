<template>
  <form
    class="space-y-4 py-6 px-4"
    @submit="onSubmit">
    <FormField
      v-slot="{ componentField, value }"
      name="kd">
      <FormItem>
        <FormLabel>
          KD
          <span>{{ value?.[0] }}</span>
        </FormLabel>
        <FormControl>
          <Slider
            :model-value="componentField.modelValue"
            :default-value="[34]"
            :max="100"
            :min="0"
            :step="1"
            :name="componentField.name"
            @update:model-value="(val) => updateSlider('kd', val[0])" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>

    <FormField
      v-slot="{ componentField, value }"
      name="volume">
      <FormItem>
        <FormLabel>
          Volume
          <span>{{ value?.[0] }}</span>
        </FormLabel>
        <FormControl>
          <Slider
            :model-value="componentField.modelValue"
            :default-value="[33]"
            :max="100"
            :min="0"
            :step="1"
            :name="componentField.name"
            @update:model-value="(val) => updateSlider('volume', val[0])" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>

    <FormField
      v-slot="{ componentField, value }"
      name="gap">
      <FormItem>
        <FormLabel>
          GAP
          <span>{{ value?.[0] }}</span>
        </FormLabel>
        <FormControl>
          <Slider
            :model-value="componentField.modelValue"
            :default-value="[33]"
            :max="100"
            :min="0"
            :step="1"
            :name="componentField.name"
            @update:model-value="(val) => updateSlider('gap', val[0])" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>
    <div class="flex justify-between">
      <Button
        variant="secondary"
        type="button"
        @click="resetSliders">
        Reset
      </Button>
      <Button type="submit">Calculate</Button>
    </div>
  </form>
</template>

<script setup>
import { toTypedSchema } from '@vee-validate/zod'
import { useForm } from 'vee-validate'
import * as z from 'zod'

const emit = defineEmits(['scoreSlidersChange'])

const formSchema = toTypedSchema(
  z.object({
    kd: z.array(z.number().min(0).max(100)),
    volume: z.array(z.number().min(0).max(100)),
    gap: z.array(z.number().min(0).max(100))
  })
)

const form = useForm({
  validationSchema: formSchema,
  initialValues: {
    kd: [34],
    volume: [33],
    gap: [33]
  }
})

let inputHistory = ['kd', 'volume', 'gap']

// Dynamically adjust slider values
const updateSlider = (field, value) => {
  if (field != inputHistory[0]) {
    inputHistory = [field, ...inputHistory.filter((item) => item !== field)]
  }

  let change = form.values[field][0] - value

  if (
    form.values[inputHistory[2]][0] + change < 0 ||
    form.values[inputHistory[2]][0] + change > 100
  ) {
    form.setFieldValue(inputHistory[1], [
      form.values[inputHistory[1]][0] + change
    ])
  } else {
    form.setFieldValue(inputHistory[2], [
      form.values[inputHistory[2]][0] + change
    ])
  }

  form.setFieldValue(field, [value])
}

const onSubmit = form.handleSubmit((values) => {
  emit('scoreSlidersChange', values)
})

const resetSliders = () => {
  form.setFieldValue('kd', [34])
  form.setFieldValue('volume', [33])
  form.setFieldValue('gap', [33])
}

const sliderUpdated = () => {}
</script>
