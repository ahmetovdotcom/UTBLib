<script setup lang="ts">
import {useRouter,useRoute} from 'vue-router';
import {sections,allowedSection,firstSection,routeId,routeText,routeTab,usePageRoute,useNavigationGuard,clearNavigationMemory} from './navigation';
import CatalogPublication from './CatalogPublication.vue';
import PrimarySpecialties from './PrimarySpecialties.vue';
import {authStorage} from "./authStorage";
import {computed,ref,toRaw,onMounted,onUnmounted,watch,nextTick} from 'vue';
import {type SF,type MF,type Spec,type Config,type DT,type RecordData,makeField,makeSubfield,prepareRecord,cleanRecord,cloneField,move,codesFor,configuredSpec} from './catalog';
import VocabularyInput from './VocabularyInput.vue';
import RepeatSettings from './RepeatSettings.vue';
import CatalogAdvancedSearch from './CatalogAdvancedSearch.vue';
import {emptyCatalogSearch,normalizeCatalogSearch,fetchCatalogRecords,type SearchCondition} from './catalogSearch';
import AuthorMarkInput from './AuthorMarkInput.vue';
import IsbnLookup from './IsbnLookup.vue';
import BookPhotos from './BookPhotos.vue';
import {insertPhotoFields,type PhotoSelection} from './bookPhotos';
import UsersPage from './UsersPage.vue';
import AccountMenu from './AccountMenu.vue';
import {setUserScope} from './authStorage';
import {insertIsbn,type IsbnRow} from './isbn';
import HoldingsPanel from './HoldingsPanel.vue';
import AcquisitionsPage from './AcquisitionsPage.vue';
import KsuPage from './KsuPage.vue';
import ReportsPage from './ReportsPage.vue';
import CatalogAttention from './CatalogAttention.vue';
import StatisticsPage from './StatisticsPage.vue';
import CirculationStatistics from './CirculationStatistics.vue';
import CopyDescription from './CopyDescription.vue';
import {summaryTabs} from './summaryBookTabs';
import SummaryBookPage from './SummaryBookPage.vue';
import InventoryBookPage from './InventoryBookPage.vue';
import BookFundPage from './BookFundPage.vue';
import ReadersPage from './ReadersPage.vue';
import CirculationPage from './CirculationPage.vue';
import VisitsPage from './VisitsPage.vue';
import EventsPage from './EventsPage.vue';
import AttendancePage from './AttendancePage.vue';
import SiteContentPage from './SiteContentPage.vue';
const router=useRouter(),route=useRoute();
const page=computed({get:()=>String(route.name||'catalog'),set:(name:string)=>{void router.push({name});}});
const canGoBack=computed(()=>{void route.fullPath;return typeof window.history.state?.back==='string';});
function goBack(){if(canGoBack.value)router.back();}
const recordOrigin=ref('/catalog');
function openReaderIssue(id:number){void router.push({name:'circulation',query:{tab:'issue',reader:id}});}
const visitCode=ref('');
function openReader(id:number){void router.push({name:'readers',query:{reader:id}});}
function openVisit(code:string){visitCode.value=code;page.value='visits';}

const statisticsOpen=ref(false),summaryOpen=ref(false);
const visibleSummaryTabs=computed(()=>summaryTabs.filter(([key])=>can(key==='inventory'?'catalog.view':'ksu.view')));
const activeSummaryTab=computed(()=>visibleSummaryTabs.value.find(([key])=>key===route.query.tab)?.[0]||visibleSummaryTabs.value[0]?.[0]);
function openSummary(tab=visibleSummaryTabs.value[0]?.[0]){
 if(!tab)return;
 summaryOpen.value=true;
 void router.push({name:'summary-book',query:{tab,year:route.name==='summary-book'?route.query.year:undefined}});
}
function openAttendance(){page.value='attendance';statisticsOpen.value=true;window.scrollTo(0,0);}
import WithdrawalsPage from './WithdrawalsPage.vue';
import VocabularySettings from './VocabularySettings.vue';
import SettingsTransfer from './SettingsTransfer.vue';
import {fieldName,subName,ru} from './ru';
function openKsuReceipt(id:number){void router.push({name:'acquisitions',query:{receipt:id}});}
async function openKsuRecord(id:number){await edit({id} as RecordData);}
function openAttention(){moduleOpen.value=true;page.value='attention';}
async function openAttentionRecord(id:number){await edit({id} as RecordData);}
function finishCloseEditor(){editor.value=null;rawOpen.value=false;if(window.history.state?.back===recordOrigin.value)router.back();else void router.push(recordOrigin.value);}
const moduleOpen=ref(false),deleteTarget=ref<RecordData|null>(null),deleteDialog=ref<HTMLDialogElement|null>(null);
watch(deleteTarget,async target=>{await nextTick();if(target){error.value='';deleteDialog.value?.showModal();}else deleteDialog.value?.close();});
const vocabularyEntries=ref<any[]>([]);
const username=ref(''),password=ref(''),csrf=ref(''),currentUser=ref<any>(null);
function can(permission:string){return currentUser.value?.role==='admin'||currentUser.value?.permissions.includes(permission);}
const publicationLoading=ref(false);
const connected=ref(false),busy=ref(false),error=ref(''),message=ref('');
const localFields=ref<Spec[]>([]),defaultConfig=ref<Config[]>([]),markerField:MF={tag:'000'},gostKind=ref<'single'|'component'>('single'),gostPreview=ref<any>(null),gostSource=ref('');
const dictionary=ref<Spec[]>([]),types=ref<DT[]>([]),records=ref<RecordData[]>([]),q=ref(''),filterType=ref(0),offset=ref(0);
const advancedOpen=ref(false),searchConditions=ref<SearchCondition[]>([]),searchMatch=ref<'all'|'any'>('all'),appliedSearch=ref(emptyCatalogSearch());
const draftSearch=()=>({q:q.value,type_id:filterType.value,udc:'',conditions:searchConditions.value,match:searchMatch.value});
const searchChanged=computed(()=>JSON.stringify(draftSearch())!==JSON.stringify(appliedSearch.value));
const hasSearch=computed(()=>!!(appliedSearch.value.q||appliedSearch.value.type_id||appliedSearch.value.conditions.length));
const profile=ref<DT>({id:0,name:'',config:[]}),profileBaseline=ref(''),fieldQuery=ref(''),editor=ref<RecordData|null>(null),baseline=ref('');
watch(()=>page.value==='catalog'&&editor.value!==null,opened=>{
 if(opened)window.scrollTo({top:0,left:0,behavior:'instant'});
},{flush:'post'});
const codedOpen=ref(false),recordTab=ref('description'),creationKey=ref('');
const pendingRecord=ref<any>(null);
try{pendingRecord.value=JSON.parse(authStorage.getItem('pending-record')||'null');}catch{}
function clearPendingRecord(){authStorage.removeItem('pending-record');pendingRecord.value=null;}
async function acceptSaved(saved:any){editor.value={is_faculty_work:saved.is_faculty_work,use_first_page_cover:saved.use_first_page_cover,electronic_file:saved.electronic_file,id:saved.id,type_id:saved.type_id,version:saved.version,primary_specialty:saved.primary_specialty,marc:saved.marc};prepareRecord(editor.value!,activeType.value,specs.value);baseline.value=JSON.stringify(cleanRecord(editor.value!));await router.replace({name:'catalog',query:{record:saved.id,tab:recordTab.value},state:{recordOrigin:recordOrigin.value}});rawOpen.value=false;await loadVocabulary();message.value='Запись сохранена'+(saved.warnings.length?' · '+saved.warnings.map(localError).join('; '):'');await search();}
async function postNewRecord(body:any){authStorage.setItem('pending-record',JSON.stringify(body));pendingRecord.value=body;let saved;try{saved=await api('/records','POST',body);}catch(e){const status=(e as any).status;if(status>=400&&status<500)clearPendingRecord();throw e;}clearPendingRecord();recordTab.value=body.initial_acquisition?'holdings':'description';await acceptSaved(saved);}
async function recoverRecord(){await run(async()=>{await postNewRecord(pendingRecord.value);});}

const expanded=ref(new Set<number>()),addCode=ref<Record<number,string>>({}),raw=ref(''),rawOpen=ref(false);
const menu=ref<{x:number,y:number,field:MF,sub?:SF}|null>(null),referenceTag=ref('245'),showObsolete=ref(false);
const ids=new WeakMap<object,number>();let nextId=0;
function uid(o:object){o=toRaw(o);if(!ids.has(o))ids.set(o,++nextId);return ids.get(o)!;}
const officialSpecs=computed(()=>Object.fromEntries(dictionary.value.map(f=>[f.tag,f])));
const localSpecs=computed(()=>Object.fromEntries(localFields.value.map(f=>[f.tag,f])));
const baseSpecs=computed(()=>{const config=page.value==='types'?profile.value.config:activeType.value?.config||[];return {...officialSpecs.value,...Object.fromEntries(config.filter(c=>c.local&&localSpecs.value[c.tag]).map(c=>[c.tag,localSpecs.value[c.tag]]))};});
const specs=computed(()=>{const config=page.value==='types'?profile.value.config:activeType.value?.config||[];return {...baseSpecs.value,...Object.fromEntries(config.filter(c=>baseSpecs.value[c.tag]).map(c=>[c.tag,configuredSpec(baseSpecs.value[c.tag],c)]))};});
const available=computed(()=>(page.value==='types'?Object.values({...officialSpecs.value,...localSpecs.value}):dictionary.value).filter(f=>(showObsolete.value||!f.obsolete)&&(f.tag+' '+(f.local?f.label:fieldName(f.tag,f.label))+' '+f.label).toLowerCase().includes(fieldQuery.value.toLowerCase())));
const activeType=computed(()=>types.value.find(t=>t.id===editor.value?.type_id));
const visible=computed(()=>activeType.value?.config.flatMap(c=>c.tag==='000'?[markerField]:editor.value?.marc.fields.filter(f=>f.tag===c.tag)||[])||[]);
const hidden=computed(()=>editor.value?cleanRecord(editor.value).marc.fields.filter(f=>!activeType.value?.config.some(c=>c.tag===f.tag)).length:0);
const dirty=computed(()=>!!editor.value&&JSON.stringify(cleanRecord(editor.value))!==baseline.value);
const filled=computed(()=>visible.value.filter(f=>f.value?.trim()||f.subfields?.some(s=>s.value.trim()&&!(f.tag==='084'&&s.code==='2'))).length);
const refSpec=computed(()=>officialSpecs.value[referenceTag.value]);
function fieldLabel(tag:string){return activeType.value?.config.find(c=>c.tag===tag)?.label||fieldName(tag,specs.value[tag]?.label);}
function sfLabel(f:MF,s:SF){const label=specs.value[f.tag]?.subfields.find(d=>d.code===s.code)?.label||'';return specs.value[f.tag]?.local?label||('Подполе $'+s.code):subName(f.tag,s.code,label);}
function required(f:MF){return !!activeType.value?.config.find(c=>c.tag===f.tag)?.required;}
function orderedSubs(f:MF){const config=activeType.value?.config.find(c=>c.tag===f.tag);const order=config?.subfields.length?config.subfields:(specs.value[f.tag]&&config?codesFor(specs.value[f.tag],config):[]);return [...(f.subfields||[])].filter(s=>!config?.local||!config.subfields.length||config.subfields.includes(s.code)).sort((a,b)=>{const ai=order.indexOf(a.code),bi=order.indexOf(b.code);return (ai<0?999:ai)-(bi<0?999:bi);});}
function primary(f:MF){return orderedSubs(f)[0];}
function extra(f:MF){return orderedSubs(f).slice(1);}
function toggleDetails(f:MF){const id=uid(f);if(expanded.value.has(id))expanded.value.delete(id);else expanded.value.add(id);}
function options(f:MF){const cfg=activeType.value?.config.find(c=>c.tag===f.tag);return (specs.value[f.tag]?.subfields||[]).filter(s=>(!cfg?.subfields.length||cfg.subfields.includes(s.code))&&(s.repeatable||!f.subfields?.some(x=>x.code===s.code)));}
function localError(detail:unknown):string{
 if(Array.isArray(detail))return detail.map(d=>typeof d==='object'?'Проверьте формат введённых данных.':localError(d)).join('\n');
 let s=String(detail);const map:Record<string,string>={'Administrator key required':'Неверный ключ доступа. Проверьте ключ и попробуйте снова.','Type name already exists':'Тип с таким названием уже существует.','Name is empty':'Введите название типа документа.','Record changed or deleted; reload before saving':'Запись изменена другим пользователем. Откройте актуальную версию и согласуйте изменения.','required by document type':'обязательное поле — введите значение','not repeatable':'повторение не допускается','Leader must contain 24 ASCII characters':'Маркер записи должен содержать 24 символа ASCII','unknown/local field preserved':'локальное поле сохранено','unknown subfield preserved':'локальное подполе сохранено','obsolete':'устаревший элемент','Unknown document type':'Выберите тип документа','Record not found':'Запись не найдена. Возможно, она уже удалена.','Version required':'Не указана версия записи','Duplicate profile fields':'Поле выбрано в настройках несколько раз'};
 for(const [a,b] of Object.entries(map))s=s.replaceAll(a,b);
 return s.replace(/indicator (\d) must be one ASCII character/g,'индикатор $1 должен содержать один символ ASCII').replace(/control field must have only value/g,'контрольное поле должно содержать только значение').replace(/data field needs subfields, not value/g,'поле должно содержать подполя вместо одного значения').replace(/invalid indicator (\d):/g,'недопустимое значение индикатора $1:').replace(/expected (\d+) characters/g,'необходимо $1 символов');
}
async function api(path:string,method='GET',body?:unknown){const r=await fetch('/api'+path,{method,credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf.value},body:body===undefined?undefined:JSON.stringify(body)});if(r.status===204)return null;const data=await r.json();if(!r.ok){if(r.status===401&&!['/auth/login','/college-login'].includes(path)){signedOut();}throw Object.assign(Error(localError(data.detail)),{status:r.status,usage:data.usage});}return data;}
function signedOut(){q.value='';filterType.value=0;searchConditions.value=[];searchMatch.value='all';advancedOpen.value=false;appliedSearch.value=emptyCatalogSearch();offset.value=0;connected.value=false;currentUser.value=null;csrf.value='';editor.value=null;pendingRecord.value=null;records.value=[];menu.value=null;rawOpen.value=false;deleteTarget.value=null;setUserScope(null);clearNavigationMemory();message.value='Войдите с логином и паролем.';}
async function logout(){if(dirty.value&&!window.confirm('Выйти без сохранения изменений записи?'))return;await run(async()=>{await api('/auth/logout','POST');signedOut();});}
const collegeWorkspace=ref(false);
const collegeDialog=ref<HTMLDialogElement|null>(null);
const collegeCopyRows=ref<{id:number;inventory_number:string;status:string;college_confirmed_at:string|null}[]>([]);
const collegeOffset=ref(0), collegeTotal=ref(0);
async function loadCollegeCopies(recordId:number,offset=0){
 const data=await api('/records/'+recordId+'/copies?offset='+offset);
 collegeCopyRows.value=data.items;
 collegeOffset.value=offset;
 collegeTotal.value=data.count??data.total;
}
async function openCollegeConfirmation(recordId:number){
 await run(async()=>{await loadCollegeCopies(recordId);collegeDialog.value?.showModal();});
}
async function confirmCollegeCopy(copyId:number,undo=false){
 await run(async()=>{
  const data=await api('/copies/'+copyId+'/confirm-college'+(undo?'?undo=true':''),'POST');
  const row=collegeCopyRows.value.find(item=>item.id===copyId);
  if(row)row.college_confirmed_at=data.college_confirmed_at;
 });
}
async function loadSession(data:any){
 collegeWorkspace.value=data.workspace==='college';
 currentUser.value=data.user;csrf.value=data.csrf_token;setUserScope(data.workspace==='college' ? `college:${data.user.id}` : data.user.id);
 try{pendingRecord.value=JSON.parse(authStorage.getItem('pending-record')||'null');}catch{pendingRecord.value=null;}
 if(can('catalog.view')){const d=await api('/dictionary');dictionary.value=d.fields;localFields.value=d.local_fields||[];defaultConfig.value=d.default_config||[];types.value=await api('/types');selectProfile(types.value[0]);await search();}
 editor.value=null;connected.value=true;
 if(page.value!=='not-found'&&!allowedSection(page.value,can,currentUser.value.role==='admin'))await router.replace({name:firstSection(can,currentUser.value.role==='admin')});
 await nextTick();await catalogNavigation.refresh();
}
async function restoreSession(){try{await loadSession(await api('/auth/me'));}catch{signedOut();}}
async function run(fn:()=>Promise<void>){if(busy.value)return;busy.value=true;error.value='';message.value='';try{await fn();}catch(e){error.value=e instanceof Error?e.message:String(e);}finally{busy.value=false;}}
async function login(){await run(async()=>{
 const college=username.value.trim().toLowerCase().startsWith('college.');
 const path=college?'/college-login':'/auth/login';
 const data=await api(path,'POST',{username:username.value,password:password.value});password.value='';await loadSession(data);});}
function authorSource(tag:string){return editor.value?.marc.fields.find(f=>f.tag===tag)?.subfields?.find(s=>s.code==='a')?.value||'';}
function vocabSettings(f:MF,code:string){if(f.tag==='097'&&code==='b')return {auto_add:false,allow_edit:true};return activeType.value?.config.find(c=>c.tag===f.tag)?.vocabularies?.[code];}
function vocabEntries(f:MF,code:string){return vocabularyEntries.value.filter(e=>e.tag===f.tag&&e.code===code);}
async function loadVocabulary(){const id=editor.value?.type_id;vocabularyEntries.value=[];if(!id)return;try{const entries=await api('/types/'+id+'/vocabulary');if(editor.value?.type_id===id)vocabularyEntries.value=entries;}catch(e){error.value=String(e);}}
watch(()=>editor.value?.type_id,loadVocabulary);
watch(page,()=>{if(page.value==='catalog'&&editor.value)loadVocabulary();});
async function changeCatalogPage(delta:number){await run(async()=>{const previous=offset.value;offset.value=Math.max(0,previous+delta);try{await search();}catch(e){offset.value=previous;throw e;}await router.push({name:'catalog',query:offset.value?{offset:offset.value}:{}});});}
async function search(){records.value=await fetchCatalogRecords(api,appliedSearch.value,offset.value);}
function openAdvancedSearch(){error.value='';advancedOpen.value=true;}
async function applyAdvancedSearch(conditions:SearchCondition[],match:'all'|'any'){await run(async()=>{const previous=searchConditions.value,previousMatch=searchMatch.value;try{searchConditions.value=conditions;searchMatch.value=match;await applyCatalogSearch();advancedOpen.value=false;}catch(e){searchConditions.value=previous;searchMatch.value=previousMatch;throw e;}});}
async function applyCatalogSearch(){
 const submitted=JSON.stringify(draftSearch());
 let filters;try{filters=normalizeCatalogSearch(draftSearch());}catch(e){advancedOpen.value=true;throw e;}
 const found=await fetchCatalogRecords(api,filters);
 appliedSearch.value=filters;offset.value=0;records.value=found;
 if(page.value==='catalog'&&!route.query.record&&route.query.offset)await router.replace({name:'catalog'});
 if(JSON.stringify(draftSearch())===submitted){q.value=filters.q;searchConditions.value=filters.conditions.map(c=>({...c}));}
}
async function resetCatalogSearch(){q.value='';filterType.value=0;searchConditions.value=[];searchMatch.value='all';await applyCatalogSearch();}

function selectProfile(t?:DT){profile.value=t?JSON.parse(JSON.stringify(t)):{id:0,name:'',config:JSON.parse(JSON.stringify(defaultConfig.value))};profileBaseline.value=JSON.stringify(profile.value);}
function toggle(tag:string){const i=profile.value.config.findIndex(c=>c.tag===tag);if(i>=0)profile.value.config.splice(i,1);else profile.value.config.push({tag,label:localSpecs.value[tag]?.label||'',local:!!localSpecs.value[tag],required:tag==='000',subfields:[]});}
async function saveProfile(){await run(async()=>{const {id,...body}=profile.value;profile.value=await api('/types'+(id?'/'+id:''),id?'PUT':'POST',body);profileBaseline.value=JSON.stringify(profile.value);types.value=await api('/types');if(editor.value){prepareRecord(editor.value,activeType.value,specs.value);await loadVocabulary();}message.value='Настройки сохранены. Рабочий лист обновлён.';});}
async function refreshSettings(){await run(async()=>{types.value=await api('/types');selectProfile(types.value.find(t=>t.id===profile.value.id)||types.value[0]);if(editor.value){prepareRecord(editor.value,activeType.value,specs.value);await loadVocabulary();}});}
function configChanged(event:Event){const id=Number((event.target as HTMLSelectElement).value);selectProfile(types.value.find(t=>t.id===id));}
function fillOperator(){
 if(!editor.value||editor.value.id||!currentUser.value)return;
 let fields=editor.value.marc.fields.filter(f=>f.tag==='097');
 if(!fields.length&&activeType.value?.config.some(c=>c.tag==='097'&&c.local)){
  const field:MF={tag:'097',ind1:' ',ind2:' ',subfields:[]};editor.value.marc.fields.push(field);fields=[field];
 }
 for(const [index,f] of fields.entries()){
  f.subfields=(f.subfields||[]).filter(s=>s.code!=='b');
  if(index===0)f.subfields.push({code:'b',value:currentUser.value.display_name});
 }
}
function initializeRecord(){if(pendingRecord.value){error.value='Сначала восстановите незавершённое сохранение записи.';return;}recordTab.value='description';creationKey.value=crypto.randomUUID();editor.value={type_id:types.value[0]?.id||0,marc:{leader:'00000nam a2200000   4500',fields:[]}};prepareRecord(editor.value,activeType.value,specs.value);fillOperator();baseline.value=JSON.stringify(cleanRecord(editor.value));expanded.value.clear();rawOpen.value=false;codedOpen.value=false;gostPreview.value=null;gostKind.value='single';error.value='';message.value='';}
function applyIsbn(rows:IsbnRow[],selected:boolean[]){
 if(!editor.value||editor.value.id)return;
 insertIsbn(rows,editor.value.marc.fields,selected,tag=>makeField(specs.value[tag],activeType.value?.config.find(c=>c.tag===tag)||{tag,label:'',required:false,subfields:[]}));
 prepareRecord(editor.value,activeType.value,specs.value);gostPreview.value=null;
 message.value='Сведения вставлены. Проверьте описание перед сохранением; дополнительные поля доступны в полной записи.';
}
function applyPhotos(selections:PhotoSelection[]){
 if(!editor.value||!can('catalog.edit'))return;
 try{
  const fields=insertPhotoFields(cleanRecord(editor.value).marc.fields,selections,specs.value,tag=>makeField(specs.value[tag],activeType.value?.config.find(c=>c.tag===tag)||{tag,label:'',required:false,subfields:[]}));
  editor.value.marc.fields=fields;prepareRecord(editor.value,activeType.value,specs.value);
  for(const f of fields)if(selections.some(s=>s.selected&&s.row.tag===f.tag))expanded.value.add(uid(f));
  gostPreview.value=null;recordTab.value='description';error.value='';
  message.value='Выбранные сведения вставлены в форму. Проверьте их и сохраните запись.';
 }catch(e){error.value=e instanceof Error?e.message:String(e);}
}
async function loadRecord(r:RecordData){const path=route.fullPath,wasBusy=busy.value;busy.value=true;error.value='';try{const loaded=await api('/records/'+r.id);if(route.fullPath!==path||!connected.value)return;recordTab.value='description';editor.value=loaded;prepareRecord(editor.value!,activeType.value,specs.value);baseline.value=JSON.stringify(cleanRecord(editor.value!));expanded.value.clear();rawOpen.value=false;codedOpen.value=false;gostPreview.value=null;gostKind.value=activeType.value?.name==='Научная статья'?'component':'single';}catch(e){error.value=String(e);}finally{busy.value=wasBusy;}}
function changeType(){gostPreview.value=null;gostKind.value=activeType.value?.name==='Научная статья'?'component':'single';if(editor.value){prepareRecord(editor.value,activeType.value,specs.value);}}
function openCatalog(){page.value='catalog';}
function closeEditor(){if(window.history.state?.back===recordOrigin.value)router.back();else void router.push(recordOrigin.value);}
async function saveRecord(){if(!can('catalog.edit')||publicationLoading.value)return;await run(async()=>{if(!editor.value)return;if(pendingRecord.value){throw Error('Восстановите незавершённое сохранение кнопкой выше. Повтор будет отправлен с исходными данными.');}const {id,...body}=cleanRecord(editor.value);if(id){await acceptSaved(await api('/records/'+id,'PUT',body));}else{await postNewRecord({...body,request_key:creationKey.value,initial_acquisition:null});}});}

async function deleteRecord(){if(!deleteTarget.value?.id||busy.value)return;const target=deleteTarget.value;await run(async()=>{await api('/records/'+target.id+'?version='+target.version,'DELETE');if(editor.value?.id===target.id){finishCloseEditor();}deleteTarget.value=null;if(records.value.length===1&&records.value[0]?.id===target.id&&offset.value>0)offset.value=Math.max(0,offset.value-50);await search();message.value='Запись №'+target.id+' удалена';});}
function title(r:RecordData){return r.marc.fields.find(f=>f.tag==='245')?.subfields?.filter(s=>s.code==='a').map(s=>s.value.trim()).filter(Boolean).join(' ')||'Без заглавия';}
function udc(r:RecordData){return r.marc.fields.filter(f=>f.tag==='080').flatMap(f=>(f.subfields||[]).filter(s=>s.code==='a').map(s=>s.value.trim())).filter(Boolean).join('; ')||'—';}
function author(r:RecordData){return r.marc.fields.find(f=>f.tag==='100')?.subfields?.find(s=>s.code==='a')?.value||'—';}
function openMenu(e:MouseEvent,f:MF,sub?:SF){
  const target=e.target;
  if(e.type==='contextmenu'&&target instanceof HTMLElement&&(target.closest('input,textarea,select')||target.isContentEditable)){menu.value=null;return;}
  if(!can('catalog.edit'))return;
  e.preventDefault();menu.value={x:Math.max(8,Math.min(e.clientX,window.innerWidth-285)),y:Math.max(8,Math.min(e.clientY,window.innerHeight-235)),field:f,sub};
}
function canRepeat(){if(!menu.value||technical(menu.value.field,menu.value.sub))return false;const {field,sub}=menu.value;return sub?!!specs.value[field.tag]?.subfields.find(s=>s.code===sub.code)?.repeatable:!!specs.value[field.tag]?.repeatable;}
function repeatablePrimary(){if(!menu.value||menu.value.sub)return;const f=menu.value.field,s=primary(f);return s&&!technical(f,s)&&specs.value[f.tag]?.subfields.find(x=>x.code===s.code)?.repeatable?s:undefined;}
function duplicatePrimary(){const s=repeatablePrimary();if(menu.value&&s){menu.value.sub=s;duplicate();}}
function canRemove(){if(!menu.value||technical(menu.value.field,menu.value.sub))return false;return menu.value.sub?!(required(menu.value.field)&&menu.value.field.subfields?.length===1):!required(menu.value.field);}
function duplicate(){if(!menu.value||!canRepeat()||!editor.value)return;const {field,sub}=menu.value;if(sub){const i=field.subfields!.indexOf(sub);field.subfields!.splice(i+1,0,{...sub});expanded.value.add(uid(field));}else{const i=editor.value.marc.fields.indexOf(field);editor.value.marc.fields.splice(i+1,0,cloneField(field));}menu.value=null;}
function remove(){if(!menu.value||!canRemove()||!editor.value)return;const {field,sub}=menu.value;if(sub)field.subfields!.splice(field.subfields!.indexOf(sub),1);else editor.value.marc.fields.splice(editor.value.marc.fields.indexOf(field),1);menu.value=null;}
function addSub(f:MF){const code=addCode.value[uid(f)]||options(f)[0]?.code;if(!code)return;f.subfields??=[];f.subfields.push(makeSubfield(code));expanded.value.add(uid(f));addCode.value[uid(f)]='';}
function technical(f:MF,sub?:SF){return ['000','001','005','008'].includes(f.tag)||(f.tag==='990'&&specs.value[f.tag]?.local&&(!sub||['d','e','f'].includes(sub.code)));}
function codedValue(){return editor.value?.marc.fields.find(f=>f.tag==='008')?.value||'';}
function codedPart(start:number,length:number){return codedValue().slice(start,start+length);}
function setCoded(start:number,length:number,event:Event){
 if(!editor.value)return;
 let f=editor.value.marc.fields.find(f=>f.tag==='008');
 if(!f){f={tag:'008',value:''};editor.value.marc.fields.push(f);}
 if(f.value&&f.value.length!==40){error.value='В поле 008 не 40 символов. Проверьте исходную запись в служебных данных.';return;}
 const date=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Almaty',year:'2-digit',month:'2-digit',day:'2-digit'}).format(new Date()).replaceAll('-','');
 const value=f.value||date+'|'.repeat(34);
 const part=(event.target as HTMLInputElement).value.padEnd(length,' ').slice(0,length);
 f.value=value.slice(0,start)+part+value.slice(start+length);
}
async function buildGost(){await run(async()=>{const marc=cleanRecord(editor.value!).marc;gostPreview.value=await api('/gost/preview','POST',{marc,kind:gostKind.value});gostSource.value=JSON.stringify(marc)+gostKind.value;});}
const gostStale=computed(()=>!!editor.value&&gostSource.value!==JSON.stringify(cleanRecord(editor.value).marc)+gostKind.value);
function restore(tag:string){const cfg=activeType.value?.config.find(c=>c.tag===tag);if(editor.value&&cfg)editor.value.marc.fields.push(makeField(specs.value[tag],cfg));}
function openRaw(){raw.value=JSON.stringify(cleanRecord(editor.value!).marc,null,2);rawOpen.value=true;}
function applyRaw(){try{const data=JSON.parse(raw.value);if(!data||typeof data.leader!=='string'||!Array.isArray(data.fields)||data.fields.some((f:MF)=>!f||typeof f.tag!=='string'||!/^\d{3}$/.test(f.tag)||(f.value!==undefined&&typeof f.value!=='string')||(f.ind1!==undefined&&typeof f.ind1!=='string')||(f.ind2!==undefined&&typeof f.ind2!=='string')||(f.subfields!==undefined&&(!Array.isArray(f.subfields)||f.subfields.some(s=>!s||typeof s.code!=='string'||typeof s.value!=='string')))))throw Error('Проверьте структуру записи: нужны маркер leader и массив полей fields.');editor.value!.marc=data;prepareRecord(editor.value!,activeType.value,specs.value);rawOpen.value=false;error.value='';}catch(e){error.value='Не удалось прочитать запись. '+String(e);}}
function nextInput(e:KeyboardEvent){if(e.shiftKey||e.ctrlKey||e.metaKey)return;e.preventDefault();const inputs=Array.from(document.querySelectorAll<HTMLInputElement>('.value-input:not([readonly])'));const i=inputs.indexOf(e.target as HTMLInputElement);inputs[i+1]?.focus();}
function dismiss(){menu.value=null;}
function onKey(e:KeyboardEvent){if(e.key==='Escape'){menu.value=null;rawOpen.value=false;}if((e.ctrlKey||e.metaKey)&&e.key==='s'&&editor.value&&!document.querySelector('dialog[open]')){e.preventDefault();if(!busy.value&&!rawOpen.value)saveRecord();}}
function beforeUnload(e:BeforeUnloadEvent){if(dirty.value||publicationLoading.value){e.preventDefault();e.returnValue='';}}
onMounted(()=>{restoreSession();window.addEventListener('click',dismiss);window.addEventListener('keydown',onKey);window.addEventListener('resize',dismiss);window.addEventListener('scroll',dismiss,true);window.addEventListener('beforeunload',beforeUnload);});
onUnmounted(()=>{window.removeEventListener('click',dismiss);window.removeEventListener('keydown',onKey);window.removeEventListener('resize',dismiss);window.removeEventListener('scroll',dismiss,true);window.removeEventListener('beforeunload',beforeUnload);});

function startRecord(){if(pendingRecord.value){error.value='Сначала восстановите незавершённое сохранение записи.';return;}recordOrigin.value=route.fullPath;void router.push({name:'catalog',query:{record:'new'},state:{recordOrigin:recordOrigin.value}});}
async function edit(r:RecordData){recordOrigin.value=route.fullPath;await router.push({name:'catalog',query:{record:r.id},state:{recordOrigin:recordOrigin.value}});}
function recordSection(tab:string){void router.push({name:'catalog',query:{...route.query,tab},state:{recordOrigin:recordOrigin.value}});}
const catalogNavigation=usePageRoute('catalog',async query=>{
 if(!connected.value||!can('catalog.view'))return;
 const origin=window.history.state?.recordOrigin;if(typeof origin==='string'&&origin.startsWith('/')&&!origin.startsWith('//'))recordOrigin.value=origin;
 const id=routeId(query,'record'),creating=routeText(query,'record')==='new';
 if(creating){if(!can('catalog.edit')){error.value='Нет права создавать записи.';return;}if(!editor.value||editor.value.id)initializeRecord();}
 else if(id){if(editor.value?.id!==id){editor.value=null;await loadRecord({id} as RecordData);}}
 else {editor.value=null;const next=routeId(query,'offset');if(offset.value!==next){offset.value=next;await search();}}
 recordTab.value=routeTab(query,['description','holdings'],'description');
});
useNavigationGuard('catalog',()=>dirty.value||rawOpen.value,()=>busy.value||publicationLoading.value,(to,from)=>to.record===from.record);
useNavigationGuard('types',()=>JSON.stringify(profile.value)!==profileBaseline.value,()=>busy.value);
const removeAccessGuard=router.beforeEach(to=>{
 if(!connected.value||to.name==='not-found')return;
 const name=String(to.name);
 if(!allowedSection(name,can,currentUser.value?.role==='admin')){
  const fallback=firstSection(can,currentUser.value?.role==='admin');
  if(name===fallback)return;
  error.value='Нет доступа к этому разделу.';return {name:fallback,replace:true};
 }
});
watch(()=>route.fullPath,()=>{
 if(['attention','types','reference'].includes(page.value))moduleOpen.value=true;
 if(page.value==='summary-book')summaryOpen.value=true;
 if(['statistics','book-fund','attendance','circulation-statistics'].includes(page.value))statisticsOpen.value=true;
 if(page.value!=='catalog'){editor.value=null;rawOpen.value=false;}
 document.title=sections[page.value]?.title ? sections[page.value].title+' · OQI.LIB' : 'OQI.LIB';
});
onUnmounted(removeAccessGuard);

</script>
<template>
<div class="app-shell">
<aside v-if="connected" class="sidebar"><div class="brand"><span class="brand-icon oqi-brand-icon"><img src="/oqi-logo.png" alt="OQI.LIB"></span><div>OQI.LIB<small>Рабочее место библиотекаря</small></div></div><div class="nav-caption">МОДУЛИ БИБЛИОТЕКИ</div><nav class="module-nav" aria-label="Основная навигация"><div v-if="can('catalog.view')" class="module-nav-row"><button class="module-link" :class="{active:page==='catalog'}" @click="openCatalog" aria-label="Каталогизация и классификация"><span class="module-icon" aria-hidden="true">▤</span><span class="module-label">Каталогизация<br><span class="module-second">и классификация</span></span></button><button class="module-expand" :aria-expanded="moduleOpen" aria-controls="catalog-submenu" :aria-label="moduleOpen?'Скрыть подразделы каталогизации':'Показать подразделы каталогизации'" @click="moduleOpen=!moduleOpen">{{moduleOpen?'▾':'▸'}}</button></div><div v-if="can('catalog.view')" v-show="moduleOpen" id="catalog-submenu" class="module-submenu"><button :class="{active:page==='attention'}" @click="openAttention">⚑ <span>Требует внимания</span></button><button v-if="can('settings.edit')" :class="{active:page==='types'}" @click="page='types'">☷ <span>Настройка ввода</span></button><button :class="{active:page==='reference'}" @click="page='reference'">▧ <span>Справочник полей</span></button></div><button v-if="can('acquisitions.view')" class="module-link" :class="{active:page==='acquisitions'}" @click="page='acquisitions'" aria-label="Поступления"><span class="module-icon" aria-hidden="true">↙</span><span class="module-label">Поступления</span></button><button v-if="can('ksu.view')" class="module-link" :class="{active:page==='ksu'}" @click="page='ksu'" aria-label="КСУ"><span class="module-icon" aria-hidden="true">▦</span><span class="module-label">КСУ</span></button><div v-if="visibleSummaryTabs.length" class="module-group"><div class="module-nav-row"><button class="module-link" :class="{active:page==='summary-book'||page==='inventory-book'}" @click="openSummary()"><span class="module-icon" aria-hidden="true">▤</span><span class="module-label">Суммарная книга</span></button><button class="module-expand" :aria-expanded="summaryOpen" aria-controls="summary-submenu" aria-label="Подразделы суммарной книги" @click="summaryOpen=!summaryOpen">{{summaryOpen?'▾':'▸'}}</button></div><div v-show="summaryOpen" id="summary-submenu" class="module-submenu"><button v-for="[key,label] in visibleSummaryTabs" :key="key" :class="{active:page==='summary-book'&&activeSummaryTab===key}" :aria-current="page==='summary-book'&&activeSummaryTab===key?'page':undefined" @click="openSummary(key)"><span>{{label}}</span></button></div></div><button v-if="can('catalog.view')" class="module-link" :class="{active:page==='reports'}" @click="page='reports'"><span class="module-icon" aria-hidden="true">▥</span><span class="module-label">Отчёты</span></button><button v-if="can('withdrawals.view')" class="module-link" :class="{active:page==='withdrawals'}" @click="page='withdrawals'" aria-label="Списание"><span class="module-icon" aria-hidden="true">↗</span><span class="module-label">Списание</span></button><button v-if="can('circulation.issue')||can('circulation.return')||can('circulation.view_any_history')||can('circulation.view_own_history')||can('loans.view_own')||can('reservations.manage')||can('fines.manage')||can('incidents.manage')||can('circulation.settings')" class="module-link" :class="{active:page==='circulation'}" @click="page='circulation'"><span class="module-icon">⇄</span><span class="module-label">Книговыдача</span></button><button v-if="can('readers.registry.view')" class="module-link" :class="{active:page==='readers'}" @click="page='readers'"><span class="module-icon">♙</span><span class="module-label">Читатели</span></button><button v-if="can('events.view')" class="module-link" :class="{active:page==='events'}" @click="page='events'"><span class="module-icon" aria-hidden="true">▦</span><span class="module-label">Мероприятия</span></button><button v-if="can('visits.record')||can('visits.view')" class="module-link" :class="{active:page==='visits'}" @click="visitCode='';page='visits'"><span class="module-icon">↪</span><span class="module-label">Посещения</span></button><div v-if="can('statistics.view')||can('visits.view')"><div class="module-nav-row"><button class="module-link" :class="{active:page==='statistics'||page==='book-fund'||page==='attendance'||page==='circulation-statistics'}" @click="page=can('statistics.view')?'statistics':'attendance';statisticsOpen=true"><span class="module-icon">▥</span><span class="module-label">Статистика</span></button><button class="module-expand" :aria-expanded="statisticsOpen" aria-controls="statistics-submenu" aria-label="Подразделы статистики" @click="statisticsOpen=!statisticsOpen">{{statisticsOpen?'▾':'▸'}}</button></div><div v-show="statisticsOpen" id="statistics-submenu" class="module-submenu"><button v-if="can('statistics.view')" :class="{active:page==='statistics'}" @click="page='statistics'" aria-label="Работа сотрудников"><span aria-hidden="true">▥</span><span>Работа сотрудников</span></button><button v-if="can('statistics.view')" :class="{active:page==='book-fund'}" @click="page='book-fund'" aria-label="Книжный фонд"><span aria-hidden="true">▤</span><span>Книжный фонд</span></button><button v-if="can('statistics.view')" :class="{active:page==='circulation-statistics'}" @click="page='circulation-statistics'">⇄ <span>Книговыдача</span></button><button v-if="can('visits.view')" :class="{active:page==='attendance'}" @click="openAttendance"><span aria-hidden="true">↪</span><span>Отчёт по посещаемости</span></button></div></div><button v-if="can('site.manage')" class="module-link" :class="{active:page==='site'}" @click="page='site'"><span class="module-icon">◎</span><span class="module-label">Сайт</span></button><button v-if="currentUser?.role==='admin'" class="module-link" :class="{active:page==='users'}" @click="page='users'" aria-label="Пользователи и права"><span class="module-icon" aria-hidden="true">⚙</span><span class="module-label">Пользователи и права</span></button></nav><div class="sidebar-bottom"><span class="online-dot"></span> Локальный каталог<small>Библиографический формат MARC21</small></div></aside>
<div class="workspace" :style="!connected?{marginLeft:0}:{}"><header class="topbar"><span>OQI.LIB <span class="crumb">/</span> {{page==='summary-book'?'Суммарная книга':page==='inventory-book'?'Инвентарная книга':page==='reports'?'Отчёты':page==='site'?'Сайт библиотеки':page==='attention'?'Требует внимания':page==='circulation'?'Книговыдача':page==='readers'?'Читатели':page==='events'?'Мероприятия':page==='visits'?'Посещения':page==='circulation-statistics'?'Статистика · Книговыдача':page==='statistics'?'Статистика · Работа сотрудников':page==='book-fund'?'Статистика · Книжный фонд':page==='attendance'?'Статистика · Посещаемость':page==='ksu'?'КСУ · Поступления':page==='users'?'Пользователи и права':page==='withdrawals'?'Списание':page==='acquisitions'?'Поступления':'Каталогизация и классификация'}}</span><div v-if="connected" class="user-chip"><span>{{currentUser.display_name}} · {{currentUser.role==='admin'?'Администратор':currentUser.role==='viewer'?'Наблюдатель':currentUser.role==='reader'?'Читатель':currentUser.role==='manager'?'Руководитель':'Библиотекарь'}}</span><AccountMenu :api="api" @changed="signedOut" /><button :disabled="busy" @click="logout">Выйти</button></div></header>
<main>
<div v-if="connected" class="workspace-history"><button type="button" :disabled="!canGoBack||busy" @click="goBack" aria-label="Назад к предыдущей странице">← Назад</button></div>
<form v-if="!connected" class="login card" @submit.prevent="login"><div class="eyebrow">ДОБРО ПОЖАЛОВАТЬ</div><h1>Ваш библиотечный каталог</h1><p>Создавайте описания документов и настраивайте рабочие листы для каждого типа.</p><label>Логин<input v-model="username" autocomplete="username" required maxlength="80" autofocus></label><label>Пароль<input v-model="password" type="password" autocomplete="current-password" required maxlength="256"></label><button class="primary" :disabled="busy">Войти в каталог →</button></form>
<template v-else>
<section v-if="page==='not-found'||page==='unavailable'" class="card"><h1>{{page==='not-found'?'Страница не найдена':'Нет доступных разделов'}}</h1><p>Выберите доступный раздел в меню или вернитесь назад.</p></section>
<div v-if="pendingRecord&&can('catalog.edit')" class="pending-note"><strong>Незавершённое сохранение новой записи</strong><p>Восстановите результат исходной операции. Повторный запрос не создаст ещё одну запись или экземпляры.</p><button :disabled="busy" @click="recoverRecord">Проверить и восстановить запись</button></div>
<CatalogAttention v-if="page==='attention'&&can('catalog.view')" :api="api" :types="types" @record="openAttentionRecord" />
<section v-if="page==='catalog'&&!editor">
<div class="page-heading"><div><div class="eyebrow">КАТАЛОГИЗАЦИЯ И КЛАССИФИКАЦИЯ</div><h1>Каталог записей</h1><p>Все библиографические описания в одном месте.</p></div><div class="record-actions"><button @click="openAttention">Требует внимания</button><button v-if="can('catalog.edit')" class="primary" @click="startRecord">＋ Создать запись</button></div></div>
<form class="search-bar card catalog-search-form" @submit.prevent="run(applyCatalogSearch)"><div class="catalog-search-basic"><input v-model="q" placeholder="Название, автор, УДК, ББК, рубрика, инвентарный номер или штрихкод" aria-label="Поиск"><select v-model="filterType" aria-label="Тип документа для поиска"><option :value="0">Все типы документов</option><option v-for="t in types" :value="t.id">{{t.name}}</option></select><button class="primary" :disabled="busy">Найти</button></div><div class="catalog-search-actions"><button type="button" :aria-expanded="advancedOpen" aria-controls="catalog-advanced-search" @click="openAdvancedSearch">Расширенный поиск<span v-if="appliedSearch.conditions.length"> · {{appliedSearch.conditions.length}}</span></button><button v-if="hasSearch||searchChanged" type="button" :disabled="busy" @click="run(resetCatalogSearch)">Сбросить всё</button><small v-if="searchChanged" role="status">Условия изменены — нажмите «Найти».</small><small v-else-if="appliedSearch.conditions.length" role="status">Применено условий: {{appliedSearch.conditions.length}} · {{appliedSearch.match==='all'?'все (И)':'любое (ИЛИ)'}}</small></div></form><CatalogAdvancedSearch :open="advancedOpen" :conditions="searchConditions" :match="searchMatch" :type-id="filterType" :api="api" :busy="busy" :error="error" @close="advancedOpen=false" @apply="applyAdvancedSearch" />

<div class="card table-wrap"><div class="table-footer" role="navigation" aria-label="Страницы каталога сверху"><span>Страница {{Math.floor(offset/50)+1}}</span><div><button :disabled="offset===0||busy" @click="changeCatalogPage(-50)">← Назад</button><button :disabled="records.length<50||busy" @click="changeCatalogPage(50)">Далее →</button></div></div><table class="catalog-table"><thead><tr><th>Документ</th><th>Автор</th><th>Тип документа</th><th>УДК</th><th><span class="sr-only">Действия</span></th></tr></thead><tbody><tr v-for="r in records" :key="r.id"><td><button class="record-title" @click="edit(r)"><span class="document-icon">▤</span>{{title(r)}}</button></td><td>{{author(r)}}</td><td><span class="pill">{{types.find(t=>t.id===r.type_id)?.name}}</span></td><td class="muted">{{udc(r)}}</td><td><div class="catalog-row-actions"><CopyDescription :record-id="r.id!" :api="api" /><button v-if="can('catalog.delete')" class="danger-link" :disabled="busy" :aria-label="'Удалить запись №'+r.id" @click="deleteTarget=r">Удалить</button></div></td></tr></tbody></table><div class="empty" v-if="!records.length"><span>▤</span><h2>{{hasSearch?'Записи не найдены':'Здесь появятся ваши записи'}}</h2><p>{{hasSearch?'Измените условия поиска или сбросьте фильтры.':'Создайте описание документа или измените условия поиска.'}}</p><button v-if="can('catalog.edit')" @click="startRecord">Создать первую запись</button></div><div class="table-footer"><span>{{records.length?'Показаны записи '+(offset+1)+'–'+(offset+records.length):'Нет записей'}}</span><div><button :disabled="offset===0||busy" @click="changeCatalogPage(-50)">← Назад</button><button :disabled="records.length<50||busy" @click="changeCatalogPage(50)">Далее →</button></div></div></div>
</section>
<section v-if="page==='catalog'&&editor" class="editor">
<div class="page-heading"><div><button class="back-link" @click="closeEditor">← Вернуться к списку</button><h1>{{editor.id?'Редактирование записи':'Новая запись'}}</h1><p>{{editor.id?'Запись № '+editor.id+' · ':''}}<span :class="{'unsaved':dirty}">{{dirty?'Есть несохранённые изменения':'Рабочий лист готов к заполнению'}}</span></p></div><div class="record-actions"><BookPhotos v-if="!rawOpen&&can('catalog.edit')" :key="String(editor.id||'new')+':'+editor.type_id" :api="api" :fields="editor.marc.fields" :type-id="editor.type_id" :record-id="editor.id" @insert="applyPhotos" /><CopyDescription :key="editor.id||'new'" :record-id="editor.id" :marc="cleanRecord(editor).marc" :kind="gostKind" :api="api" :disabled="busy||rawOpen" label="Копировать библ. запись" /><IsbnLookup v-if="!editor.id&&!rawOpen&&can('catalog.edit')" :api="api" :fields="editor.marc.fields" @insert="applyIsbn" /><button v-if="editor.id&&can('catalog.delete')" class="danger-link" :disabled="busy" @click="deleteTarget=editor">Удалить запись</button><button v-if="editor.id&&collegeWorkspace&&can('copies.edit')" type="button" :disabled="busy||rawOpen" @click="openCollegeConfirmation(editor.id)">Подтвердить наличие в колледже</button><button v-if="can('catalog.edit')" class="primary" :disabled="busy||rawOpen||publicationLoading" @click="saveRecord">✓ Сохранить запись</button></div></div>
<div v-if="editor.id" class="record-tabs"><button :class="{active:recordTab==='description'}" @click="recordSection('description')">Описание документа</button><button :class="{active:recordTab==='holdings'}" @click="recordSection('holdings')">Экземпляры</button></div>
<HoldingsPanel v-if="editor.id&&recordTab==='holdings'" :canEdit="can('copies.edit')" :recordId="editor.id" :title="title(editor)" :api="api" />
<section v-if="!can('catalog.edit')&&recordTab==='description'" class="card table-wrap"><p class="profile-note">Режим просмотра</p><PrimarySpecialties :record="editor" readonly /><table><thead><tr><th>Код</th><th>Поле</th><th>Значение</th></tr></thead><tbody><template v-for="f in cleanRecord(editor).marc.fields"><tr v-if="f.value!==undefined"><td>{{f.tag}}</td><td>{{fieldLabel(f.tag)}}</td><td>{{f.value}}</td></tr><tr v-for="s in f.subfields"><td>{{f.tag}}${{s.code}}</td><td>{{sfLabel(f,s)}}</td><td>{{s.value}}</td></tr></template></tbody></table></section>
<fieldset class="plain-fieldset" v-show="recordTab==='description'&&can('catalog.edit')" :disabled="!can('catalog.edit')"><p v-if="!can('catalog.edit')">Режим просмотра. Изменение описания недоступно.</p>

<p class="profile-note">После сохранения описания откройте «Экземпляры», добавьте книгу и выберите КСУ. Для регистрации целой партии также доступен раздел «Поступления».</p>
<div class="worksheet-toolbar card"><label>Тип документа<select v-model="editor.type_id" @change="changeType" aria-label="Тип документа"><option v-for="t in types" :value="t.id">{{t.name}}</option></select></label><div class="worksheet-status"><strong>{{filled}} <span>/ {{visible.length}}</span></strong><small>строк заполнено</small></div><button v-if="can('settings.edit')" class="text-button" @click="page='types';selectProfile(activeType)">⚙ Настроить рабочий лист</button></div>
<p class="profile-note">Служебные номера и даты заполняются при сохранении. В новой записи «Оператор» заполняется вашим ФИО. Можно выбрать другого сотрудника или ввести имя вручную — оно сохранится при дальнейших исправлениях. Журнал действий и статистика учитывают сотрудника, который вошёл в систему.</p><p class="profile-note" v-if="activeType?.config.some(c=>c.local)">Рабочий лист MARCSQL · Коды и локальные значения сохранены по вашему образцу. Дополнительные строки предназначены для описания по ГОСТ.</p><div class="sheet-hint"><span>↳</span> Вводите значения в правой колонке. <b>Enter</b> — следующая строка. <b>Правый клик</b> или <b>⋯</b> — действия с полем.<span class="required-legend">* обязательное поле</span></div>
<CatalogPublication :key="editor.id||'new'" :record="editor" :csrf="csrf" :disabled="busy" @loading="publicationLoading=$event" />
<PrimarySpecialties :record="editor" @select="editor.primary_specialty=$event" />
<div class="card table-wrap worksheet" :class="{compact:activeType?.config.some(c=>c.local)}"><table><colgroup><col class="code-col"><col class="name-col"><col></colgroup><thead><tr><th>Код</th><th>Название строки</th><th>Значение</th></tr></thead>
<tbody v-for="f in visible" :key="uid(f)" :data-field="f.tag">
<tr class="field-row" @contextmenu="openMenu($event,f)"><td class="code">{{f.tag}}<span v-if="specs[f.tag]?.local&&primary(f)" class="subcode-inline"> ${{primary(f)!.code}}</span><small v-if="visible.filter(x=>x.tag===f.tag).length>1">{{visible.filter(x=>x.tag===f.tag).indexOf(f)+1}}/{{visible.filter(x=>x.tag===f.tag).length}}</small></td><td><div class="field-name">{{specs[f.tag]?.local&&primary(f)?sfLabel(f,primary(f)!):fieldLabel(f.tag)}}<small v-if="technical(f,primary(f))" class="auto-label">Автоматически</small><span v-if="required(f)" class="asterisk">*</span><span v-if="specs[f.tag]?.repeatable" class="repeat-badge" title="Поле можно повторять">↻</span></div><button v-if="Number(f.tag)>=10&&!specs[f.tag]?.local" class="expand-button" @click="toggleDetails(f)" :aria-expanded="expanded.has(uid(f))">{{expanded.has(uid(f))?'▾ Свернуть подполя':'▸ Подполя и уточнения'}} <span v-if="extra(f).length">{{extra(f).length}}</span></button></td><td><div class="value-cell"><input v-if="f.tag==='000'" readonly class="value-input" :value="editor.marc.leader[5]" maxlength="1" aria-label="000 Маркер записи" @keydown.enter="nextInput"><VocabularyInput v-else-if="Number(f.tag)<10&&!technical(f)" v-model="f.value!" :ariaLabel="fieldLabel(f.tag)" :settings="vocabSettings(f,'_')" :entries="vocabEntries(f,'_')" @enter="nextInput" /><input v-else-if="Number(f.tag)<10" :readonly="technical(f)" class="value-input" v-model="f.value" :aria-label="fieldLabel(f.tag)" :placeholder="technical(f)?'Автоматически при сохранении':'Введите значение'" @keydown.enter="nextInput"><AuthorMarkInput v-else-if="f.tag==='090'&&primary(f)?.code==='x'" v-model="primary(f)!.value" :readonly="technical(f,primary(f))" :ariaLabel="f.tag+' '+sfLabel(f,primary(f)!)" :placeholder="sfLabel(f,primary(f)!)" :settings="vocabSettings(f,'x')" :entries="vocabEntries(f,'x')" :author="authorSource('100')" :title="authorSource('245')" @enter="nextInput" /><VocabularyInput v-else-if="primary(f)" :readonly="technical(f,primary(f))" v-model="primary(f)!.value" :ariaLabel="f.tag+' '+sfLabel(f,primary(f)!)" :placeholder="sfLabel(f,primary(f)!)" :settings="vocabSettings(f,primary(f)!.code)" :entries="vocabEntries(f,primary(f)!.code)" :bibliography-pages="f.tag==='504'&&primary(f)!.code==='a'" @enter="nextInput" /><button v-else @click="addSub(f)">＋ Добавить значение</button><button v-if="f.tag==='008'" @click="codedOpen=!codedOpen" :aria-expanded="codedOpen">Настроить характеристики</button><button class="dots" :aria-label="'Действия с полем '+f.tag" @click.stop="openMenu($event,f)">⋯</button></div></td></tr>
<tr v-if="f.tag==='008'&&codedOpen"><td colspan="3"><section class="coded-panel"><h3>Характеристики документа</h3><p>Дата создания устанавливается при сохранении. Для новой записи год и язык берутся из заполненных полей, если характеристики ещё не заданы. После сохранения уточняйте их здесь. Остальные позиции исходной строки сохраняются.</p>
<label>Характер даты<select :value="codedPart(6,1)||'|'" @change="setCoded(6,1,$event)"><option v-for="item in [['|','Не кодировать'],['s','Один год издания'],['m','Диапазон лет'],['n','Дата неизвестна'],['t','Издание и авторское право'],['r','Переиздание и оригинал'],['c','Продолжается'],['d','Прекращено'],['u','Статус неизвестен'],['e','Точная дата'],['i','Даты коллекции'],['k','Основные даты коллекции'],['p','Распространение и производство'],['q','Предположительные даты'],['b','До нашей эры']]" :value="item[0]">{{item[1]}}</option></select></label>
<label>Первый год (4 позиции)<input :value="codedPart(7,4)" maxlength="4" placeholder="2026 или uuuu" @change="setCoded(7,4,$event)"></label>
<label>Вторая дата (4 позиции)<input :value="codedPart(11,4)" maxlength="4" placeholder="Год, пробелы или uuuu" @change="setCoded(11,4,$event)"></label>
<label>Язык<select :value="codedPart(35,3)||'|||'" @change="setCoded(35,3,$event)"><option v-if="codedPart(35,3)&&!['|||','rus','kaz','eng','mul','und','zxx'].includes(codedPart(35,3))" :value="codedPart(35,3)">Исходный код: {{codedPart(35,3)}}</option><option value="|||">Не кодировать</option><option value="rus">Русский</option><option value="kaz">Казахский</option><option value="eng">Английский</option><option value="mul">Несколько языков</option><option value="und">Не определён</option><option value="zxx">Без языкового содержания</option></select></label>
<label>Место издания<select :value="codedPart(15,3)||'|||'" @change="setCoded(15,3,$event)"><option v-if="codedPart(15,3)&&!['|||','kz ','ru ','xx ','vp '].includes(codedPart(15,3))" :value="codedPart(15,3)">Исходный код: {{codedPart(15,3)}}</option><option value="|||">Не кодировать</option><option value="kz ">Казахстан</option><option value="ru ">Россия</option><option value="xx ">Место неизвестно</option><option value="vp ">Разные места</option></select></label><label>Другое место — код MARC<input :value="codedPart(15,3)" maxlength="3" placeholder="Код из справочника MARC" @change="setCoded(15,3,$event)"></label><p>Код места издания не всегда совпадает с ISO-кодом страны. Специальные характеристики материала доступны в полной записи; здесь они не перезаписываются.</p>
</section></td></tr><template v-if="expanded.has(uid(f))||specs[f.tag]?.local">
<tr v-for="s in extra(f)" :key="uid(s)" class="subfield-row" @contextmenu="openMenu($event,f,s)"><td class="code subcode">${{s.code}}</td><td>{{sfLabel(f,s)}}</td><td><div class="value-cell"><AuthorMarkInput v-if="f.tag==='090'&&s.code==='x'" v-model="s.value" :readonly="technical(f,s)" :ariaLabel="f.tag+'$'+s.code+' '+sfLabel(f,s)" :placeholder="sfLabel(f,s)" :settings="vocabSettings(f,s.code)" :entries="vocabEntries(f,s.code)" :author="authorSource('100')" :title="authorSource('245')" @enter="nextInput" /><VocabularyInput v-else :readonly="technical(f,s)" v-model="s.value" :ariaLabel="f.tag+'$'+s.code+' '+sfLabel(f,s)" :placeholder="sfLabel(f,s)" :settings="vocabSettings(f,s.code)" :entries="vocabEntries(f,s.code)" :bibliography-pages="f.tag==='504'&&s.code==='a'" @enter="nextInput" /><button class="dots" :aria-label="'Действия с подполем '+f.tag+'$'+s.code" @click.stop="openMenu($event,f,s)">⋯</button></div></td></tr>
<tr class="field-tools" v-if="!specs[f.tag]?.local||expanded.has(uid(f))"><td></td><td colspan="2"><div class="inline-tools"><select :value="addCode[uid(f)]||''" @change="addCode[uid(f)]=($event.target as HTMLSelectElement).value" :aria-label="'Добавить подполе '+f.tag"><option value="">Выберите дополнительное подполе</option><option v-for="s in options(f)" :value="s.code">${{s.code}} · {{specs[f.tag]?.local?s.label:subName(f.tag,s.code,s.label)}}</option></select><button :disabled="!options(f).length||!addCode[uid(f)]" @click="addSub(f)">＋ Добавить</button><details class="indicators"><summary>Индикаторы</summary><div v-for="position in [1,2]" class="indicator-control"><label>{{position}} · {{ru(specs[f.tag]?.indicators.find(i=>i.position===position)?.label)}}<select v-if="position===1" v-model="f.ind1"><option v-if="!specs[f.tag]?.indicators.find(i=>i.position===1)?.values.some(v=>v.code===f.ind1)" :value="f.ind1">{{f.ind1===' '?'Пробел':f.ind1}}</option><option v-for="v in specs[f.tag]?.indicators.find(i=>i.position===1)?.values" :value="v.code">{{v.code===' '?'Пробел':v.code}} · {{ru(v.label)}}</option></select><select v-else v-model="f.ind2"><option v-if="!specs[f.tag]?.indicators.find(i=>i.position===2)?.values.some(v=>v.code===f.ind2)" :value="f.ind2">{{f.ind2===' '?'Пробел':f.ind2}}</option><option v-for="v in specs[f.tag]?.indicators.find(i=>i.position===2)?.values" :value="v.code">{{v.code===' '?'Пробел':v.code}} · {{ru(v.label)}}</option></select></label></div></details></div></td></tr>
</template></tbody></table>
<div class="empty" v-if="!visible.length"><h2>Рабочий лист пуст</h2><p>Выберите поля на вкладке «Настройка ввода».</p><button @click="page='types';selectProfile(activeType)">Настроить поля</button></div></div>
<div class="restore-fields" v-if="activeType?.config.some(c=>!visible.some(f=>f.tag===c.tag))"><span>Вернуть строку:</span><button v-for="c in activeType?.config.filter(c=>!visible.some(f=>f.tag===c.tag))" @click="restore(c.tag)">＋ {{c.tag}} {{c.label||fieldName(c.tag,specs[c.tag]?.label)}}</button></div>
<section class="card gost-panel"><div class="page-heading"><div><h2>Библиографическая запись · ГОСТ Р 7.0.100–2018</h2><p>Порядок областей описания отличается от порядка строк рабочего листа.</p></div><button @click="buildGost" :disabled="busy">Сформировать описание</button></div><label>Вид описания<select v-model="gostKind" aria-label="Вид описания"><option value="single">Одноуровневое описание</option><option value="component">Составная часть (статья)</option></select></label><template v-if="gostPreview"><p v-if="gostStale" class="unsaved">Запись изменена. Сформируйте описание заново.</p><blockquote>{{gostPreview.record_text||gostPreview.text||'Заполните сведения о документе.'}}</blockquote><p><b>Черновик для проверки каталогизатором.</b> {{gostPreview.scope}}</p><ul><li v-for="issue in gostPreview.issues">{{issue.message}} <small>ГОСТ, п. {{issue.clause}}</small></li></ul></template></section><div class="editor-footer"><span v-if="hidden" class="muted">Дополнительных скрытых полей: {{hidden}}. Их данные сохраняются.</span><details><summary>Служебные данные записи</summary><label>Маркер записи<input class="mono" :value="editor.marc.leader" readonly></label><button @click="openRaw">Полная запись JSON</button></details><span class="muted">Ctrl / ⌘ + S — сохранить</span></div>
</fieldset>
</section>
<UsersPage v-if="page==='users'&&currentUser.role==='admin'" :api="api" :currentId="currentUser.id" @selfChanged="signedOut" />
<WithdrawalsPage v-if="page==='withdrawals'&&can('withdrawals.view')" :canCreate="can('withdrawals.create')" :api="api" />
<CirculationPage @reader="openReader" v-if="page==='circulation'" :api="api" :can="can" />
<ReadersPage v-if="page==='readers'&&can('readers.registry.view')" :api="api" :can="can" :is-admin="currentUser.role==='admin'" @visit="openVisit" @issue="openReaderIssue" />
<SiteContentPage v-if="page==='site'&&can('site.manage')" :api="api" :csrf="csrf" />
<EventsPage v-if="page==='events'&&can('events.view')" :api="api" :can="can" @reader="openReader" /><VisitsPage v-if="page==='visits'&&(can('visits.record')||can('visits.view'))" :api="api" :can="can" :initial-code="visitCode" @reader="openReader" @report="openAttendance" />
<StatisticsPage v-if="page==='statistics'&&can('statistics.view')" :api="api" @record="openKsuRecord" />
<AttendancePage v-if="page==='attendance'&&can('visits.view')" :api="api" :can="can" @reader="openReader" />
<BookFundPage v-if="page==='book-fund'&&can('statistics.view')" :api="api" />
<CirculationStatistics v-if="page==='circulation-statistics'&&can('statistics.view')" :api="api" :can="can" @record="openKsuRecord" />
<SummaryBookPage v-if="page==='summary-book'" :api="api" :can="can" @record="openKsuRecord" />
<InventoryBookPage v-if="page==='inventory-book'&&can('catalog.view')" :api="api" @record="openKsuRecord" />
<ReportsPage v-if="page==='reports'&&can('catalog.view')" :api="api" :csrf="csrf" @record="openKsuRecord" />
<KsuPage v-if="page==='ksu'&&can('ksu.view')" :canEdit="can('ksu.edit')" :api="api" @record="openKsuRecord" @receipt="openKsuReceipt" />
<AcquisitionsPage v-if="page==='acquisitions'&&can('acquisitions.view')" :canEdit="can('acquisitions.edit')" :canCancel="can('acquisitions.cancel')" :api="api" />
<section v-if="page==='types'&&can('settings.edit')">
<div class="page-heading"><div><div class="eyebrow">РАБОЧИЕ ЛИСТЫ</div><h1>Настройка ввода</h1><p>Какие строки видит каталогизатор и в каком порядке их заполняет.</p></div><button class="primary" :disabled="busy||!profile.name.trim()" @click="saveProfile">Сохранить настройки</button></div>
<SettingsTransfer :api="api" @imported="refreshSettings" />
<div class="card type-toolbar"><label>Тип документа<select :value="profile.id" @change="configChanged" aria-label="Тип документа"><option :value="0">Новый тип документа</option><option v-for="t in types" :value="t.id">{{t.name}}</option></select></label><label>Название типа<input v-model="profile.name" placeholder="Например, Диссертация"></label><button @click="selectProfile()">＋ Создать тип</button></div>
<div class="settings-grid"><div class="card"><div class="section-heading"><h2>Строки рабочего листа <span class="counter">{{profile.config.length}}</span></h2><p>Порядок сверху вниз соответствует последовательности ввода.</p></div><div class="selected-fields"><div v-for="(c,i) in profile.config" :key="c.tag" class="config-field" :data-config-field="c.tag"><div class="config-line"><span class="position">{{i+1}}</span><span class="code">{{c.tag}}</span><input v-model="c.label" :placeholder="fieldName(c.tag,specs[c.tag]?.label)" :aria-label="'Название строки '+c.tag"><button class="icon-button" :disabled="i===0" :aria-label="'Поднять поле '+c.tag" @click="move(profile.config,i,-1)">↑</button><button class="icon-button" :disabled="i===profile.config.length-1" :aria-label="'Опустить поле '+c.tag" @click="move(profile.config,i,1)">↓</button><button class="icon-button" :aria-label="'Скрыть поле '+c.tag" @click="toggle(c.tag)">×</button></div><div class="config-meta"><label class="check-label"><input type="checkbox" v-model="c.required">Обязательное</label></div><RepeatSettings v-if="baseSpecs[c.tag]" :config="c" :spec="baseSpecs[c.tag]" /><details class="subfield-settings"><summary>Подполя: {{c.subfields.length?'выбрано '+c.subfields.length:'основные по умолчанию'}}</summary><p>Отметьте нужные подполя в порядке ввода. Без выбора показываются основные, остальные можно добавить в записи.</p><div v-if="c.subfields.length" class="chosen-subfields"><div v-for="(code,j) in c.subfields" :key="code"><span class="code">${{code}}</span><span>{{specs[c.tag]?.local?specs[c.tag]?.subfields.find(s=>s.code===code)?.label:subName(c.tag,code,specs[c.tag]?.subfields.find(s=>s.code===code)?.label)}}</span><button :disabled="j===0" :aria-label="'Поднять подполе '+c.tag+'$'+code" @click="move(c.subfields,j,-1)">↑</button><button :disabled="j===c.subfields.length-1" :aria-label="'Опустить подполе '+c.tag+'$'+code" @click="move(c.subfields,j,1)">↓</button></div></div><label v-for="s in specs[c.tag]?.subfields" class="check-label"><input type="checkbox" v-model="c.subfields" :value="s.code"><span class="code">${{s.code}}</span>{{specs[c.tag]?.local?s.label:subName(c.tag,s.code,s.label)}}</label></details><VocabularySettings v-if="!['000','001','005','008'].includes(c.tag)" :config="c" :spec="specs[c.tag]" :typeId="profile.id" :type-name="profile.name" :api="api" /></div><div class="empty" v-if="!profile.config.length"><h2>Выберите поля справа</h2><p>Начните с заглавия, автора и выходных данных.</p></div></div></div>
<div class="card field-picker"><div class="section-heading"><h2>Добавить поля</h2><input v-model="fieldQuery" placeholder="Код или название на русском" aria-label="Найти поле"><label class="check-label"><input type="checkbox" v-model="showObsolete">Показать устаревшие</label></div><div class="picker-list"><label v-for="f in available" :key="f.tag" :class="{picked:profile.config.some(c=>c.tag===f.tag)}"><input type="checkbox" :checked="profile.config.some(c=>c.tag===f.tag)" @change="toggle(f.tag)"><span class="code">{{f.tag}}</span><span>{{f.local?f.label:fieldName(f.tag,f.label)}}<small v-if="f.obsolete">Устаревшее поле</small></span></label></div></div></div>
</section>
<section v-if="page==='reference'"><div class="page-heading"><div><div class="eyebrow">СПРАВОЧНИК MARC21</div><h1>Поля библиографической записи</h1><p>Русские названия, подполя и правила повторения.</p></div><span class="pill">{{dictionary.length}} полей</span></div><div class="reference-grid"><div class="card field-picker"><div class="section-heading"><input v-model="fieldQuery" placeholder="Код или название" aria-label="Поиск по справочнику"><label class="check-label"><input type="checkbox" v-model="showObsolete">Показать устаревшие</label></div><div class="picker-list"><button v-for="f in available" :class="{picked:referenceTag===f.tag}" @click="referenceTag=f.tag"><span class="code">{{f.tag}}</span>{{f.local?f.label:fieldName(f.tag,f.label)}}</button></div></div><div v-if="refSpec" class="card reference-detail"><div class="eyebrow">ПОЛЕ {{refSpec.tag}}</div><h2>{{fieldName(refSpec.tag,refSpec.label)}}</h2><p><span class="pill">{{refSpec.repeatable?'Можно повторять':'Без повторений'}}</span><span v-if="refSpec.obsolete" class="pill">Устаревшее</span></p><h3>Подполя</h3><table><thead><tr><th>Код</th><th>Название</th><th>Повторение</th></tr></thead><tbody><tr v-for="s in refSpec.subfields"><td class="code">${{s.code}}</td><td>{{subName(refSpec.tag,s.code,s.label)}}</td><td>{{s.repeatable?'Да':'Нет'}}</td></tr></tbody></table><div v-for="ind in refSpec.indicators"><h3>Индикатор {{ind.position}} · {{ru(ind.label)}}</h3><p v-for="v in ind.values"><span class="code">{{v.code===' '?'Пробел':v.code}}</span> — {{ru(v.label)}}</p></div><details><summary>Оригинал описания на английском</summary><pre>{{refSpec.documentation}}</pre></details><a href="https://www.loc.gov/marc/bibliographic/ecbdlist.html" target="_blank" rel="noreferrer">Официальный источник MARC21 ↗</a></div></div></section>
</template>
<div v-if="error" role="alert" class="toast error"><b>Проверьте данные</b><div>{{error}}</div><button @click="error=''" aria-label="Закрыть сообщение">×</button></div><div v-if="message" role="status" class="toast success">✓ {{message}}<button @click="message=''" aria-label="Закрыть сообщение">×</button></div><div v-if="busy" class="loading" role="status">Обработка…</div>
</main></div></div>
<div v-if="menu" class="context-menu" role="menu" :style="{left:menu.x+'px',top:menu.y+'px'}" @click.stop><div class="menu-title">{{menu.field.tag}}{{menu.sub?'$'+menu.sub.code:''}} · {{menu.sub?'Подполе':'Поле'}}</div><button role="menuitem" :disabled="!canRepeat()" @click="duplicate">⧉ Дублировать {{menu.sub?'подполе':'поле'}}<small v-if="!canRepeat()">Повторение не допускается</small></button><button v-if="repeatablePrimary()" role="menuitem" @click="duplicatePrimary">⧉ Дублировать значение ${{repeatablePrimary()!.code}}</button><button role="menuitem" :disabled="!canRemove()" @click="remove">× Удалить {{menu.sub?'подполе':'поле'}}<small v-if="!canRemove()">Обязательная строка</small></button><button v-if="!menu.sub" role="menuitem" @click="toggleDetails(menu.field);menu=null">☷ Подполя и уточнения</button></div>
<div v-if="rawOpen" class="modal-backdrop"><section class="modal card" role="dialog" aria-modal="true" aria-label="Полная запись"><h2>Полная запись</h2><p>Служебный режим: все поля, включая скрытые и локальные.</p><textarea v-model="raw" rows="18" aria-label="Полная MARC запись"></textarea><div class="modal-actions"><button @click="rawOpen=false">Отмена</button><button class="primary" @click="applyRaw">Применить к рабочему листу</button></div></section></div>
<dialog ref="collegeDialog" class="modal card" aria-labelledby="college-confirmation-title">
  <h2 id="college-confirmation-title">Подтвердить наличие в колледже</h2>
  <p>Отметьте экземпляр по его инвентарному номеру.</p>
  <p v-if="error" role="alert">{{error}}</p>
  <p v-if="!collegeCopyRows.length">У записи пока нет экземпляров.</p>
  <div v-else class="table-wrap" style="max-height:50vh;overflow:auto">
    <table><thead><tr><th>Инвентарный номер</th><th>Наличие</th></tr></thead><tbody>
      <tr v-for="copy in collegeCopyRows" :key="copy.id">
        <td>{{copy.inventory_number}}</td>
        <td><template v-if="copy.college_confirmed_at"><span>Подтверждено</span> <button type="button" :disabled="busy||copy.status!=='active'" @click="confirmCollegeCopy(copy.id,true)">Отменить подтверждение</button></template>
          <button v-else-if="copy.status==='active'" type="button" :disabled="busy" @click="confirmCollegeCopy(copy.id)">Подтвердить</button>
          <span v-else>Экземпляр не действует</span></td>
      </tr>
    </tbody></table>
  </div>
  <div class="record-actions">
    <button v-if="collegeOffset>0" type="button" :disabled="busy" @click="run(()=>loadCollegeCopies(editor!.id!,collegeOffset-50))">Назад</button>
    <button v-if="collegeOffset+50<collegeTotal" type="button" :disabled="busy" @click="run(()=>loadCollegeCopies(editor!.id!,collegeOffset+50))">Далее</button>
    <button type="button" @click="collegeDialog?.close()">Закрыть</button>
  </div>
</dialog>
<dialog ref="deleteDialog" class="modal small card record-delete-dialog" aria-labelledby="delete-title" @cancel="busy?$event.preventDefault():deleteTarget=null" @close="deleteTarget=null"><template v-if="deleteTarget"><h2 id="delete-title">Удалить запись из каталога?</h2><p><strong>{{title(deleteTarget)}}</strong><br>Запись №{{deleteTarget.id}}</p><p>Удаление необратимо. Тип документа и справочники останутся. Несохранённые изменения этой записи будут потеряны.</p><p v-if="error" role="alert" class="delete-error">{{error}}</p><div class="modal-actions"><button autofocus :disabled="busy" @click="deleteTarget=null">Отмена</button><button class="danger-button" :disabled="busy" @click="deleteRecord">Удалить запись</button></div></template></dialog>
</template>

<style scoped>
.workspace-history{margin-bottom:16px}.workspace-history button{font-size:13px;padding:7px 12px}
.catalog-search-form{display:block}.catalog-search-basic{display:flex;align-items:center;gap:12px}.catalog-search-basic>input:first-child{flex:2;min-width:200px}.catalog-search-basic>input{flex:1;min-width:130px}.catalog-search-basic>select{max-width:220px;min-width:140px}.catalog-search-actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:14px}.catalog-search-actions button{font-size:12px}.catalog-search-actions small{color:#6f8194;font-size:12px}@media(max-width:1100px){.catalog-search-basic{flex-wrap:wrap}.catalog-search-basic>input:first-child{flex-basis:100%}}@media(max-width:780px){.catalog-search-basic>input,.catalog-search-basic>select{min-width:0;max-width:100%;width:100%;flex-basis:100%}}
</style>
