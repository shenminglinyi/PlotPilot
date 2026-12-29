import { createRouter, createWebHistory } from 'vue-router'

const Home = () => import('../views/Home.vue')
const Workbench = () => import('../views/Workbench.vue')
const Chapter = () => import('../views/Chapter.vue')
const Cast = () => import('../views/Cast.vue')
const CharacterGraph = () => import('../views/CharacterGraph.vue')
const LocationGraph = () => import('../views/LocationGraph.vue')
const SquareView = () => import('../views/SquareView.vue')
const CharacterSchedulerSimulator = () =>
  import('../components/debug/CharacterSchedulerSimulator.vue')

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from, saved) {
    if (to.path !== from.path && (to.name === 'Square' || to.name === 'PromptTools')) {
      return saved ?? { top: 0 }
    }
  },
  routes: [
    { path: '/', name: 'Home', component: Home },
    { path: '/plugins/character-candidates', name: 'CharacterCandidates', component: () => import('../views/CharacterCandidates.vue') },
    { path: '/book/:slug/workbench', name: 'Workbench', component: Workbench },
    { path: '/book/:slug/cast', name: 'Cast', component: Cast },
    { path: '/book/:slug/chapter/:id', name: 'Chapter', component: Chapter },
    { path: '/book/:slug/characters', name: 'CharacterGraph', component: CharacterGraph },
    { path: '/book/:slug/location-graph', name: 'LocationGraph', component: LocationGraph },
    { path: '/tools', name: 'PromptTools', component: () => import('../components/workbench/PromptPlaza.vue') },
    { path: '/play/:id?', name: 'Play', component: () => import('../features/play/PlayView.vue') },
    { path: '/square', name: 'Square', component: SquareView },
    {
      path: '/debug/scheduler',
      name: 'CharacterSchedulerSimulator',
      component: CharacterSchedulerSimulator,
    },
  ],
})

export default router
