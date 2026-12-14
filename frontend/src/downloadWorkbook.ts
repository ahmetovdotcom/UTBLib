export async function downloadWorkbook(path:string, filename:string){
 const response=await fetch(path,{credentials:'same-origin'});
 if(!response.ok)throw new Error('Не удалось скачать Excel ('+response.status+').');
 const url=URL.createObjectURL(await response.blob());
 const link=document.createElement('a');
 link.href=url;
 link.download=filename;
 link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
