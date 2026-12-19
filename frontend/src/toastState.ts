export type ToastType='success'|'info'|'warning'|'error'
export const TOAST_MS:Record<ToastType,number>={success:3000,info:4000,warning:5000,error:0}
export type Toast={id:number;type:ToastType;message:string}
export function addToast(list:Toast[],item:Toast):Toast[]{
 // A repeated background polling failure should not flood the stack.
 if(!item.message.trim()||list.some(v=>v.type===item.type&&v.message===item.message))return list
 return [...list,item]
}
export function remainingTime(remaining:number,started:number,now:number){
 return Math.max(0,remaining-Math.max(0,now-started))
}
