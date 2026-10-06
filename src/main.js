import './styles.css';
import { mountProApplication } from './ui/pro-application.js';

const unmount = mountProApplication(document.querySelector('#app'));
if (import.meta.hot) import.meta.hot.dispose(unmount);
