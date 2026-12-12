import {isInternalTool} from './mcpToolLocalization.js';

// Replace the selection with the authorized Internal catalog, irrespective of search.
export const internalToolNames=tools=>[...new Set(tools.filter(isInternalTool).map(tool=>tool.name))];

// Coalesce focus/visibility/poll refreshes, without caching authorization data.
export function createToolCatalogLoader({getSession,fetchFn=globalThis.fetch}) {
  let active=null;
  return {
    load() {
      const token=getSession()?.accessToken;
      if(!token){this.cancel();return Promise.resolve(null);}
      if(active?.token===token)return active.promise;
      this.cancel();
      const task={token,controller:new AbortController()};active=task;
      task.promise=Promise.resolve().then(async()=>{
        const response=await fetchFn('/api/v1/chat/tools',{
          headers:{Authorization:`Bearer ${token}`},signal:task.controller.signal,
        });
        if(!response.ok)throw Object.assign(new Error('Không tải được danh mục công cụ'),{status:response.status});
        const payload=await response.json();
        if(task.controller.signal.aborted||getSession()?.accessToken!==token)return null;
        if(!Array.isArray(payload.data))throw new Error('Phản hồi danh mục công cụ không hợp lệ');
        return payload.data;
      }).finally(()=>{if(active===task)active=null;});
      return task.promise;
    },
    cancel(){active?.controller.abort();active=null;},
  };
}
