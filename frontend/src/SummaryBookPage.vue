<script setup lang="ts">
import {summaryTabs} from './summaryBookTabs';
import {downloadWorkbook} from './downloadWorkbook';
import {computed,ref} from 'vue';
import {useRoute,useRouter} from 'vue-router';
import {usePageRoute,routeTab} from './navigation';
import InventoryBookPage from './InventoryBookPage.vue';
import KsuTableView from './KsuTableView.vue';

type Row = {id:number|string;label:string;registered_on?:string;source?:string;[key:string]:string|number|undefined};
type Report = {receipts:Row[];withdrawals:Row[];totals:Row[];layouts:Record<string,{identity:string[][];groups:{label:string;cols:string[][]}[]}>};
const props=defineProps<{api:(path:string)=>Promise<any>;can:(permission:string)=>boolean}>();
const emit=defineEmits<{record:[id:number]}>();
const availableTabs=computed(()=>summaryTabs.filter(([key])=>props.can(key==='inventory'?'catalog.view':'ksu.view')));
const route=useRoute(),router=useRouter();
const tab=computed(()=>routeTab(route.query,availableTabs.value.map(([key])=>key),availableTabs.value[0]?.[0]||'inventory'));
const title=computed(()=>summaryTabs.find(([key])=>key===tab.value)?.[1]||'Суммарная книга');
const currentYear=Number(new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'Asia/Almaty'}).format(new Date()));
const exporting=ref(false),exportError=ref('');
const year=ref(currentYear),data=ref<Report|null>(null),busy=ref(false),error=ref('');
let loadedYear=0;
usePageRoute('summary-book',async query=>{
 const value=Number(query.year);
 year.value=Number.isInteger(value)&&value>=1900&&value<=9999?value:currentYear;
 if(tab.value==='inventory'||!props.can('ksu.view')||(data.value&&loadedYear===year.value))return;
 busy.value=true;error.value='';data.value=null;
 try{data.value=await props.api('/ksu/summary-book?year='+year.value);loadedYear=year.value;}
 catch(e){error.value=e instanceof Error?e.message:String(e);}
 finally{busy.value=false;}
});
function selectYear(){void router.push({name:'summary-book',query:{tab:tab.value,year:String(year.value)}});}
const section=computed(()=>tab.value.replace(/-more$/,'') as 'receipts'|'withdrawals'|'totals');
const rows=computed(()=>data.value?.[section.value]||[]);
const layout=computed(()=>data.value?.layouts[tab.value]);
const identity=computed(()=>layout.value?.identity||[]);
const groups=computed(()=>layout.value?.groups||[]);
async function download(){
 exporting.value=true;exportError.value='';
 try{await downloadWorkbook('/api/ksu/summary-book/export?'+new URLSearchParams({year:String(loadedYear),table:tab.value}),title.value+' — '+loadedYear+'.xlsx');}
 catch(e){exportError.value=e instanceof Error?e.message:String(e);}
 finally{exporting.value=false;}
}
const columns=computed(()=>groups.value.flatMap(group=>group.cols));
const cell=(row:Row,key:string)=>key==='registered_on'?String(row[key]||'').split('-').reverse().join('.'):(row[key]??(key==='amount'?'0.00':0));
</script>

<template>
<section>
 <div class="page-heading"><h1>Суммарная книга</h1></div>
 <InventoryBookPage v-if="tab==='inventory'" section="summary-book" :api="api" @record="emit('record',$event)" />
 <template v-else>
  <form class="summary-year" @submit.prevent="selectYear">
   <label>Год <input v-model.number="year" type="number" min="1900" max="9999" required></label>
   <button :disabled="busy">Показать</button>
  </form>
  <p v-if="error" role="alert">{{error}}</p>
  <p v-else-if="busy" role="status">Загрузка…</p>
  <KsuTableView v-else-if="data" :title="title" :frozen-columns="identity.length">
   <template #controls><button :disabled="exporting" @click="download">{{exporting?'Подготовка…':'Скачать Excel'}}</button></template>
   <table>
    <thead>
     <tr><th v-for="[key,label] in identity" :key="key" rowspan="2" scope="col">{{label}}</th>
      <th v-for="group in groups" :key="group.label" :colspan="group.cols.length" scope="colgroup">{{group.label}}</th></tr>
     <tr><th v-for="[key,label] in columns" :key="key" scope="col">{{label}}</th></tr>
    </thead>
    <tbody>
     <tr v-for="row in rows" :key="row.id">
      <th v-for="[key] in identity" :key="key" scope="row">{{row[key] ? cell(row,key) : '—'}}</th>
      <td v-for="[key] in columns" :key="key">{{cell(row,key)}}</td>
     </tr>
     <tr v-if="!rows.length"><td :colspan="identity.length+columns.length">За выбранный год нет записей.</td></tr>
    </tbody>
   </table>
  </KsuTableView>
  <p v-if="exportError" role="alert">{{exportError}}</p>
  <p v-if="data" class="help">Остатки рассчитаны по экземплярам, привязанным к КСУ. Суммы учитывают только указанную стоимость в тенге. Экземпляры без классификации входят в общий итог.</p>
 </template>
</section>
</template>

<style scoped>
.summary-year{display:flex;align-items:end;gap:10px;margin-bottom:16px}
.summary-year label{display:grid;gap:4px}
.summary-year input{width:8rem}
</style>
