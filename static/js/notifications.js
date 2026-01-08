// /**
//  * Toast Notification System
//  * Provides a simple way to show toast notifications
//  */
// class ToastNotification {
//   constructor() {
//     this.container = document.createElement('div');
//     this.container.className = 'toast-container';
//     document.body.appendChild(this.container);
//   }

//   /**
//    * Show a toast notification
//    * @param {string} message - The message to display
//    * @param {string} type - Type of notification (success, error, warning, info)
//    * @param {number} duration - Duration in milliseconds (0 = infinite)
//    */
//   show(message, type = 'info', duration = 5000) {
//     const toast = document.createElement('div');
//     toast.className = `toast ${type}`;
    
//     // Icons for different notification types
//     const icons = {
//       success: '✓',
//       error: '✕',
//       warning: '⚠',
//       info: 'ℹ'
//     };

//     toast.innerHTML = `
//       <span class="icon">${icons[type] || icons.info}</span>
//       <span class="message">${message}</span>
//       <button class="close-btn" aria-label="Close">×</button>
//     `;

//     const closeBtn = toast.querySelector('.close-btn');
//     closeBtn.addEventListener('click', () => this.removeToast(toast));

//     this.container.appendChild(toast);

//     // Trigger reflow to enable animation
//     // eslint-disable-next-line no-unused-expressions
//     toast.offsetHeight;

//     // Add visible class to trigger animation
//     setTimeout(() => {
//       toast.style.opacity = '1';
//       toast.style.transform = 'translateY(0)';
//     }, 10);

//     // Auto-remove after duration if not infinite
//     if (duration > 0) {
//       setTimeout(() => {
//         this.removeToast(toast);
//       }, duration);
//     }

//     return toast;
//   }

//   removeToast(toast) {
//     toast.style.opacity = '0';
//     toast.style.transform = 'translateY(-20px)';
//     toast.style.marginBottom = `-${toast.offsetHeight}px`;
    
//     // Remove after animation completes
//     setTimeout(() => {
//       if (toast.parentNode === this.container) {
//         this.container.removeChild(toast);
//       }
//     }, 300);
//   }
// }

// // Create a global instance
// const toast = new ToastNotification();

// // Add to window object for easy access
// window.showToast = (message, type = 'info', duration = 5000) => {
//   return toast.show(message, type, duration);
// };

// // Add keyboard accessibility
// document.addEventListener('keydown', (e) => {
//   // Close all toasts on Escape key
//   if (e.key === 'Escape') {
//     const toasts = document.querySelectorAll('.toast');
//     toasts.forEach(toast => {
//       toast.dispatchEvent(new Event('click'));
//     });
//   }
// });
