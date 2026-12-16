import { createApp } from 'vue';
import App from './App.vue';
import Menu from './Menu.vue';
import Head from './Head.vue';
import './fonts.css';
import './style.css';
createApp(App).component('Menu', Menu).component('Head', Head).mount('#app');
