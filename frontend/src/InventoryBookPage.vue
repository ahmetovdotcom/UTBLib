<script setup lang="ts">
import {downloadWorkbook} from './downloadWorkbook';
import {ref} from 'vue';
import {routeText,usePageRoute} from './navigation';

type Entry={inventory_number:string;title:string;record_id:number|null;status:string;author:string;publication:string;registered_on:string|null;ksu_number:string;price:string|null;currency:string;checked_on:string|null;act_number:string|null;note:string};
type Gap={from:string;to:string};
type InventoryResult={items:Entry[];total:number;gaps?:Gap[]};
type Mode='range'|'exact'|'gaps';

const props=defineProps<{api:(path:string)=>Promise<InventoryResult>;section?:string}>();
const emit=defineEmits<{record:[id:number]}>();
const from=ref(''),to=ref(''),offset=ref(0),total=ref(0),rows=ref<Entry[]>([]);
const mode=ref<Mode>('range'),appliedMode=ref<Mode>('range'),exact=ref(''),gaps=ref<Gap[]>([]);
const busy=ref(false),error=ref('');
const limit=50;
const exporting=ref(false),exportError=ref('');
let appliedRange='';
const dateLabel=(value:string|null)=>value?value.split('-').reverse().join('.'):'—';
const statuses:Record<string,string>={active:'В фонде',withdrawn:'Списан',cancelled:'Отменён'};
const navigation=usePageRoute(props.section||'inventory-book',async query=>{
 const requestedMode=routeText(query,'mode');
 mode.value=requestedMode==='exact'||requestedMode==='gaps'?requestedMode:'range';
 appliedMode.value=mode.value;
 exact.value=routeText(query,'number');
 from.value=routeText(query,'from');
 to.value=routeText(query,'to');
 const page=Number(routeText(query,'page'));
 offset.value=Number.isSafeInteger(page)&&page>=1&&page<=Math.floor(Number.MAX_SAFE_INTEGER/limit)?(page-1)*limit:0;
 const params=new URLSearchParams({offset:String(offset.value),limit:String(limit)});
 if(mode.value==='exact'){
  params.set('exact_number',exact.value);
 }else{
  if(from.value)params.set('number_from',from.value);
  if(to.value)params.set('number_to',to.value);
  if(mode.value==='gaps')params.set('gaps','true');
 }
 appliedRange=params.toString();
 busy.value=true;
 error.value='';
 try{
  const result=await props.api('/copies/inventory-book?'+params);
  rows.value=result.items;
  gaps.value=result.gaps||[];
  total.value=result.total;
 }catch(e){
  rows.value=[];
  gaps.value=[];
  total.value=0;
  error.value=e instanceof Error?e.message:String(e);
 }finally{
  busy.value=false;
 }
});

function search(nextOffset=0){
 const query={...(props.section?{tab:'inventory',year:navigation.router?.currentRoute.value.query.year}:{}),mode:mode.value==='range'?undefined:mode.value,number:mode.value==='exact'?exact.value.trim():undefined,from:mode.value==='exact'?undefined:from.value.trim()||undefined,to:mode.value==='exact'?undefined:to.value.trim()||undefined,page:nextOffset?String(nextOffset/limit+1):undefined};
 const current=navigation.router?.currentRoute.value.query;
 if(current&&Object.keys(query).every(key=>(current[key]??undefined)===query[key as keyof typeof query])){
  void navigation.refresh();
 }else{
  navigation.go(query);
 }
}

async function download(){
 exporting.value=true;exportError.value='';
 const params=new URLSearchParams(appliedRange);
 params.delete('offset');params.delete('limit');
 params.set('format','xlsx');
 try{await downloadWorkbook('/api/copies/inventory-book?'+params,'Инвентарная книга.xlsx');}
 catch(e){exportError.value=e instanceof Error?e.message:String(e);}
 finally{exporting.value=false;}
}

function reset(){
 mode.value='range';
 exact.value='';
 from.value='';
 to.value='';
 search();
}

function turnPage(nextOffset:number){
 const query=navigation.router?.currentRoute.value.query;
 navigation.go({...(props.section?{tab:'inventory',year:query?.year}:{}),mode:query?.mode,number:query?.number,from:query?.from,to:query?.to,page:nextOffset?String(nextOffset/limit+1):undefined});
}
</script>

<template>
<section :aria-busy="busy">
 <div class="page-heading"><div><h1>Инвентарная книга</h1><p>Список экземпляров по инвентарным номерам</p></div></div>
 <form class="card inventory-filter" @submit.prevent="search()">
  <label>Режим поиска<select v-model="mode">
   <option value="range">Диапазон номеров</option>
   <option value="exact">Один номер</option>
   <option value="gaps">Свободные номера</option>
  </select></label>
  <label v-if="mode==='exact'">Инвентарный номер<input v-model.trim="exact" required maxlength="100"></label>
  <label v-if="mode!=='exact'">Номер от<input v-model="from" :required="mode==='gaps'" inputmode="numeric" pattern="[0-9]{1,100}" maxlength="100" placeholder="1"></label>
  <label v-if="mode!=='exact'">Номер до<input v-model="to" :required="mode==='gaps'" inputmode="numeric" pattern="[0-9]{1,100}" maxlength="100" placeholder="100"></label>
  <button type="submit" class="primary" :disabled="busy">Найти</button>
  <button type="button" :disabled="busy" @click="reset">Сбросить</button>
  <button v-if="mode!=='gaps' && appliedMode!=='gaps'" type="button" :disabled="busy||exporting||!!error" @click="download">{{exporting?'Подготовка…':'Скачать Excel'}}</button>
 </form>
 <p v-if="exportError" role="alert">{{exportError}}</p>
 <p v-if="error" role="alert">{{ error }}</p>
 <p v-else-if="busy" role="status">Загрузка…</p>
 <template v-else-if="appliedMode==='gaps'">
  <p v-if="!gaps.length" role="status">Свободных номеров в диапазоне нет.</p>
  <div v-else class="card table-wrap">
   <table>
    <thead><tr><th scope="col">Свободные инвентарные номера</th></tr></thead>
    <tbody><tr v-for="gap in gaps" :key="gap.from"><td>{{ gap.from===gap.to ? gap.from : gap.from+'–'+gap.to }}</td></tr></tbody>
   </table>
  </div>
 </template>
 <p v-else-if="!rows.length" role="status">Экземпляры не найдены.</p>
 <div v-if="rows.length" class="card table-wrap">
  <table>
   <thead>
    <tr><th rowspan="2">Дата записи</th><th rowspan="2">№ записи в КСУБФ</th><th rowspan="2">Инвентарный номер</th><th rowspan="2">Автор и заглавие</th><th rowspan="2">Место и год издания</th><th colspan="2">Цена</th><th rowspan="2">Отметка о проверке</th><th rowspan="2">№ акта выбытия</th><th rowspan="2">Примечание</th><th rowspan="2">Статус</th></tr>
    <tr><th scope="col">Целая часть</th><th scope="col">Дробная часть</th></tr>
   </thead>
   <tbody>
    <tr v-for="row in rows" :key="row.inventory_number">
     <td>{{ dateLabel(row.registered_on) }}</td><td>{{ row.ksu_number || '—' }}</td><td>{{ row.inventory_number }}</td>
     <td><span v-if="row.author">{{ row.author }} · </span><button v-if="row.record_id" class="record-title" @click="emit('record',row.record_id)">{{ row.title }}</button><span v-else>{{ row.title }}</span></td>
     <td>{{ row.publication || '—' }}</td><td>{{ row.price ? row.price.split('.')[0]+' '+row.currency : '—' }}</td><td>{{ row.price?.split('.')[1] || '—' }}</td>
     <td>{{ dateLabel(row.checked_on) }}</td><td>{{ row.act_number || '—' }}</td><td>{{ row.note || '—' }}</td>
     <td>{{ statuses[row.status] || row.status }}</td>
    </tr>
   </tbody>
  </table>
 </div>
 <div v-if="offset || total" class="table-footer" role="navigation" aria-label="Страницы инвентарной книги">
  <span v-if="rows.length || gaps.length">Показано {{ offset+1 }}–{{ offset+(appliedMode==='gaps'?gaps.length:rows.length) }} из {{ total }}</span>
  <div>
   <button :disabled="busy||!offset" @click="turnPage(offset-limit)">← Назад</button>
   <button :disabled="busy||offset+limit>=total" @click="turnPage(offset+limit)">Далее →</button>
  </div>
 </div>
</section>
</template>

<style scoped>
.inventory-filter {
 display:flex;
 flex-wrap:wrap;
 align-items:flex-end;
 gap:12px;
 padding:16px;
 margin-bottom:16px;
 box-sizing:border-box;
}
.inventory-filter label { display:grid; gap:6px; min-width:0; }
.inventory-filter input,
.inventory-filter select,
.inventory-filter button { min-height:42px; box-sizing:border-box; }
.inventory-filter input { width:10rem; max-width:100%; }
@media (max-width:600px) {
 .inventory-filter { padding:12px; }
 .inventory-filter label { flex:1 1 8rem; }
 .inventory-filter input,
 .inventory-filter select { width:100%; }
}
td:first-child { overflow-wrap:anywhere; }
</style>
