<template>
  <div class="grid gap-4 py-4">
    <FormField
      v-slot="{ componentField }"
      name="title">
      <FormItem>
        <FormLabel>Document Name (Optional)</FormLabel>
        <FormControl>
          <Input
            type="text"
            placeholder="Leave empty to use keyword and language"
            aria-description="Name of the document"
            v-bind="componentField" />
        </FormControl>
        <FormDescription>
          If left empty, the document name will be generated from the focus
          keyword and language
        </FormDescription>
        <FormMessage />
      </FormItem>
    </FormField>
    <FormField
      v-slot="{ componentField }"
      name="focus_keyword">
      <FormItem>
        <FormLabel>Focus Keyword</FormLabel>
        <FormControl>
          <Input
            type="text"
            v-bind="componentField"
            aria-description="Focus keyword of the page"
            :aria-describedby="undefined" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>
    <FormField
      v-slot="{ componentField }"
      name="url">
      <FormItem>
        <FormLabel>What is the URL you want to optimize?</FormLabel>
        <FormControl>
          <Input
            type="text"
            placeholder="https://allianz.de/"
            v-bind="componentField"
            aria-description="URL of the page you want to optimize"
            :aria-describedby="undefined" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>
    <FormField
      v-slot="{ componentField }"
      name="page_type">
      <FormItem>
        <FormLabel>Page Type</FormLabel>
        <FormControl>
          <Select
            v-bind="componentField"
            aria-description="Type of the page"
            :aria-describedby="undefined">
            <SelectTrigger>
              <SelectValue placeholder="Select Page Type" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem
                  :value="pageType as string"
                  v-for="(pageTypeLabel, pageType) in pageTypes">
                  {{ pageTypeLabel }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>
    <div class="grid grid-cols-2 gap-6">
      <FormField
        v-slot="{ componentField }"
        name="country"
        aria-description="Country of the page"
        :aria-describedby="undefined">
        <FormItem>
          <FormLabel>Country</FormLabel>
          <FormControl>
            <Select
              v-bind="componentField"
              aria-description="Country of the page"
              :aria-describedby="undefined">
              <SelectTrigger>
                <SelectValue placeholder="Select Country" />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="DE">Germany</SelectItem>
                  <SelectItem value="CZ">Czech Republic</SelectItem>
                  <SelectItem value="AU">Australia</SelectItem>
                  <SelectItem value="IE">Ireland</SelectItem>
                  <SelectItem value="CH">Switzerland</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>
      <FormField
        v-slot="{ componentField }"
        name="language">
        <FormItem>
          <FormLabel>Language</FormLabel>
          <FormControl>
            <Select
              v-bind="componentField"
              aria-description="Language of the page"
              :aria-describedby="undefined">
              <SelectTrigger>
                <SelectValue placeholder="Select Language" />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="DE">German</SelectItem>
                  <SelectItem value="EN">English</SelectItem>
                  <SelectItem value="CS">Czech</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>
    </div>
    <!-- Tenant Selection (only for superusers or users assigned to multiple tenants) -->
    <FormField
      v-if="
        documentStore.tenants.length > 1 ||
        (userData && userData.is_superuser === true)
      "
      v-slot="{ componentField }"
      name="tenant_id">
      <FormItem>
        <FormLabel>Team</FormLabel>
        <FormControl>
          <Select
            v-bind="componentField"
            aria-description="Team of the brief"
            :aria-describedby="undefined">
            <SelectTrigger>
              <SelectValue placeholder="Select the team" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem
                  v-for="tenant in documentStore.tenants"
                  :key="tenant.id"
                  :value="tenant.id.toString()">
                  {{ tenant.name }} ({{ tenant.domain }})
                  {{ tenant.selected ? ' - default' : '' }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>
  </div>
</template>

<script setup lang="ts">
import { useDocumentStore } from '~/store/document'
import { pageTypes } from '~/constants/general'

const documentStore = useDocumentStore()
const { data: userData } = await useFetch('/api/user-data')
</script>
