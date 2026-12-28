<template>
  <div class="lines" aria-hidden="true"><i /><i /><i /></div>
</template>
<style scoped>
.lines { display:grid; gap:10px; padding:6px 0 }
i { height:10px; border-radius:5px; background:linear-gradient(100deg,var(--color-brand-light) 25%,var(--color-brand-border) 50%,var(--color-brand-light) 75%); background-size:220% 100%; animation:wave 1.6s linear infinite }
i:nth-child(2) { width:88% }
i:last-child { width:58% }
@keyframes wave { from { background-position:110% 0 } to { background-position:-110% 0 } }
@media (prefers-reduced-motion:reduce) { i { animation:none } }
</style>
