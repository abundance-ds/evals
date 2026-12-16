<script setup>
import { onMounted, onBeforeUnmount, ref, nextTick } from 'vue';
defineProps({ text: String, label: String, align: String, plain: Boolean, active: Boolean });
const open = ref(false),
  btn = ref(),
  box = ref(),
  pos = ref({});
function place() {
  if (!open.value || !box.value) return;
  const r = btn.value.getBoundingClientRect(),
    b = box.value.getBoundingClientRect();
  const above = window.innerHeight - r.bottom < 220 && r.top > r.height + 200;
  pos.value = {
    left: Math.max(8, Math.min(window.innerWidth - b.width - 10, r.left)) + 'px',
    top: above ? 'auto' : r.bottom + 6 + 'px',
    bottom: above ? window.innerHeight - r.top + 6 + 'px' : 'auto',
    maxHeight: Math.max(128, above ? r.top - 20 : window.innerHeight - r.bottom - 18) + 'px',
    visibility: 'visible',
  };
}
function close() {
  open.value = false;
}
function toggle() {
  open.value = !open.value;
  if (open.value) {
    pos.value = { visibility: 'hidden' };
    nextTick(place);
  }
}
function outside(e) {
  if (!btn.value?.contains(e.target) && !box.value?.contains(e.target)) close();
}
function key(e) {
  if (open.value && e.key === 'Escape') {
    e.stopPropagation();
    close();
    btn.value.focus();
  }
}
onMounted(() => {
  document.addEventListener('pointerdown', outside, true);
  document.addEventListener('keydown', key, true);
  window.addEventListener('resize', place);
  document.addEventListener('scroll', place, true);
});
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', outside, true);
  document.removeEventListener('keydown', key, true);
  window.removeEventListener('resize', place);
  document.removeEventListener('scroll', place, true);
});
</script>
<template>
  <button
    type="button"
    ref="btn"
    :class="['trigger', { quiet: plain, active }]"
    :aria-label="label || text"
    :aria-expanded="open"
    @click="toggle"
  >
    <slot name="trigger">
      <span>{{ text }}</span>
    </slot>
    <i aria-hidden="true"></i>
  </button>
  <div
    ref="box"
    class="pop"
    :style="pos"
    v-if="open"
    @focusout="
      (e) => {
        if (e.relatedTarget) outside({ target: e.relatedTarget });
      }
    "
  >
    <slot :close="close" />
  </div>
</template>
