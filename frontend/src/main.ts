import { createApp } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import App from './App.vue'

import installNaiveComponents from './plugins/naive'

// 样式
import './assets/styles/main.css'
import './assets/styles/tokens-layout.css'
import './assets/styles/controls.css'

import { installGlobalFeedbackIncidentCapture } from './support/feedbackGlobalInstall'

export { initApiClient } from './api/config'

export async function mountWorkspace() {
  const app = createApp(App)
  installGlobalFeedbackIncidentCapture(app)

  app.use(createPinia())
  app.use(router)
  app.use(installNaiveComponents)

  // 路由的首个异步视图加载完再撤掉启动页，避免中间出现空白窗口。
  await router.isReady()
  app.mount('#app')
}
