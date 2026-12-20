// Use the shared client so downloads also support sessionStorage and token refresh.
export async function downloadFile(api, url, filename, { method = 'get', data } = {}) {
  const blob = await api.request({ url, method, data, responseType: 'blob' });
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}
