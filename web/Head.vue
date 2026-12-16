<script setup>
import { s, sort } from './store.js';
defineProps({ k: String, desc: { type: Boolean, default: true }, tip: String, defaultSort: Boolean });
</script>
<template>
  <th
    :aria-sort="
      s.order === k || (!s.order && defaultSort)
        ? (s.order ? s.desc : desc)
          ? 'descending'
          : 'ascending'
        : 'none'
    "
    :title="tip"
  >
    <button class="col" @click="sort(k, s.order || !defaultSort ? desc : !desc)">
      <slot />
      <span v-if="s.order === k || (!s.order && defaultSort)" class="arrow" aria-hidden="true">
        {{ (s.order ? s.desc : desc) ? '↓' : '↑' }}
      </span>
    </button>
  </th>
</template>
