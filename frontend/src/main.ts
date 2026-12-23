import { mount } from 'svelte';
import App from './App.svelte';
import '@fontsource-variable/inter/wght.css';
import './tokens.css';
import './app.css';

const target = document.getElementById('app');
if (target === null) throw new Error('The page is incomplete');
mount(App, { target });
