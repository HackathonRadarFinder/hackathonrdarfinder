import { lazy } from 'react';
<<<<<<< HEAD
const Root = lazy(() => window.location.pathname === '/demo' || window.location.pathname.startsWith('/demo/')
  ? import('./DemoPlatform.jsx') : import('./App.jsx'));
=======
// Production entrypoint is always the real backend-backed portal.
// The fictional design demo is not part of the public application bundle.
const Root = lazy(() => import('./App.jsx'));
>>>>>>> origin/develop
export default Root;
