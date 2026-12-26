import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

// https://vite.dev/config/
export default defineConfig({
  build: {
    // 大型 SPA；配合路由懒加载 + manualChunks 控制主包体
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('naive-ui')) return 'naive-ui'
          if (id.includes('echarts') || id.includes('zrender')) return 'echarts'
          if (id.includes('@vue')) return 'vue-runtime'
          return 'vendor'
        },
      },
    },
  },
  plugins: [vue()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src'),
    },
  },
  server: {
    port: 3005,
    strictPort: true,
    host: '127.0.0.1',
    proxy: {
      // 代理到后端服务器（默认 8005 端口）
      '/api': {
        target: 'http://127.0.0.1:8005',
        changeOrigin: true,
        ws: true,
        // SSE 长连接，避免代理过早断开
        timeout: 0,
        // 不要重写路径
        rewrite: (path) => path,
      },
    },
  },
})
