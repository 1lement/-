import * as T from 'three'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js'
const frame=document.querySelector('.scene')
if(frame){
 const start=document.createElement('button')
 start.textContent='Вращать в 3D'
 frame.append(start)
 start.onclick=async function openModel(){
  start.disabled=true;start.textContent='Загрузка…'
  try{
   const renderer=new T.WebGLRenderer({antialias:true,alpha:true})
   const model=(await new GLTFLoader().loadAsync('/ui/model.glb')).scene
   const scene=new T.Scene(),camera=new T.OrthographicCamera(-7.6,7.6,6.7,-6.7,.1,100)
   scene.add(model,new T.HemisphereLight(0xfffaff,0x596981,1.3))
   for(const [color,power,x,y,z] of [[0xb7d8ff,2.1,-4,8,6],[0xff6729,4,4,7,-4],[0xffffff,1,7,5,4]]){
    const l=new T.DirectionalLight(color,power);l.position.set(x,y,z);scene.add(l)
   }
   camera.position.set(8,9,15)
   const canvas=renderer.domElement
   canvas.setAttribute('aria-label','Перетащите для вращения бункера')
   frame.append(canvas)
   renderer.setPixelRatio(Math.min(2,devicePixelRatio));renderer.setSize(610,538,false)
   const control=new OrbitControls(camera,canvas)
   control.target.set(0,1.3,0);control.enablePan=false;control.enableZoom=false
   control.minPolarAngle=.25;control.maxPolarAngle=1.48;control.update()
   const render=()=>renderer.render(scene,camera)
   control.addEventListener('change',render);render()
   frame.querySelector('img').style.visibility='hidden'
   start.textContent='Закрыть 3D';start.disabled=false
   start.onclick=()=>{control.dispose();renderer.dispose();canvas.remove();frame.querySelector('img').style.visibility='';start.textContent='Вращать в 3D';start.onclick=openModel}
  }catch{start.textContent='3D недоступно'}
 }
}
