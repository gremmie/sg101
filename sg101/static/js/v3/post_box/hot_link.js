// The hot-link modal: an image address, turned into an image code in the
// active post box.
//
// Hot-Link can be pressed only while there is an address. A code that lands
// closes the modal, and the code in the post says it worked; a refusal stays
// open, saying why, with the address kept so a mistake can be corrected.

import { postForm } from '../core/http.js';
import { insertAtCursor } from './editor.js';
import { hideStatus, showStatus } from './status.js';

const SUCCESS = 'Success! The image code was added to your post.';

export function initHotLink(getTextarea) {
   const form = document.getElementById('hot-link-form');
   if (!form) {
      return () => {};
   }
   const address = form.elements.url;
   const submit = document.getElementById('hot-link-form-submit');
   const status = document.getElementById('hot-link-status');
   const close = form.closest('.reveal').querySelector('[data-close]');
   const idle = submit.value;

   // Whether a request is out; and how many times the modal has opened, so a
   // request can tell whether it was closed and opened again while out.
   let busy = false;
   let opens = 0;

   function enableSubmit(enabled) {
      submit.disabled = !enabled;
      submit.classList.toggle('disabled', !enabled);
   }

   // Between requests, Hot-Link follows the address.
   function updateSubmit() {
      if (!busy) {
         enableSubmit(address.value.trim() !== '');
      }
   }

   address.addEventListener('input', updateSubmit);

   form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (busy || address.value.trim() === '') {
         return;
      }
      hideStatus(status);
      const textarea = getTextarea();
      const opened = opens;
      busy = true;
      enableSubmit(false);
      submit.value = 'Retrieving...';
      try {
         const response = await postForm(form.action, new FormData(form));
         const { url } = await response.json();
         insertAtCursor(textarea, `![image](${url})`, { ownLine: true });
         // A modal closed during the request is hidden, and one opened again
         // since belongs to the member: neither is closed on them.
         if (opens === opened && form.offsetParent !== null) {
            // Foundation closes the modal on its own close button.
            close.click();
         } else {
            showStatus(status, SUCCESS, true);
         }
      } catch (error) {
         showStatus(status, error.message, false);
      } finally {
         busy = false;
         submit.value = idle;
         updateSubmit();
      }
   });

   updateSubmit();

   // Called as the modal opens: an empty address and no old message.
   return function reset() {
      opens += 1;
      form.reset();
      hideStatus(status);
      updateSubmit();
   };
}
