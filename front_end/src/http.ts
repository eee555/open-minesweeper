import axios from 'axios';
// import { AXIOS_BASE_URL } from './config';

import { httpErrorNotification, isRankingRefreshError } from '@/services/notification';

axios.defaults.headers['Content-Type'] = 'application/x-www-form-urlencoded';
axios.defaults.baseURL = import.meta.env.VITE_BASE_API;
const $axios = axios.create({
    timeout: 20000,
    withCredentials: true, // 必须指定这个参数，否则axios才能携带参数
});
$axios.interceptors.request.use((config) => {
    const baseURL = config.baseURL === undefined || config.baseURL === '' ? 'http://localhost' : config.baseURL;
    const path = new URL(config.url ?? '', baseURL).pathname;
    if (config.method !== 'get' && (/^\/api\/tournament\/(?:cancel|validate|weekly\/set|participant\/\d+\/reset|general\/participant\/\d+)$/).test(path)) {
        config.timeout = Math.max(config.timeout ?? 0, 25000);
    }
    return config;
});
$axios.interceptors.response.use(undefined, (error: Error) => {
    if (isRankingRefreshError(error)) httpErrorNotification(error);
    throw error;
});

// declare module 'axios' {
//     interface AxiosInstance {
//         (config: AxiosRequestConfig): Promise<any>
//     }
// }

export default $axios;

// import axios, { AxiosRequestConfig, AxiosResponse } from 'axios';
// import { ElLoading } from 'element-plus';

// let loading: any;

// const startLoading = () => {

//   interface Options {
//     lock: boolean;
//     text: string;
//     background: string;
//   };

//   const options: Options = {
//     lock: true,
//     text: "加载中...",
//     background: 'rgba(0,0,0,0.7)'
//   }
//   loading = ElLoading.service(options);
// }

// const endLoading = () => {
//   loading.close();
// }

// // 请求拦截
// axios.interceptors.request.use((config: AxiosRequestConfig) => {
//   // 加载
//   startLoading();
//   return config;
// })

// // 响应拦截
// axios.interceptors.response.use((response: AxiosResponse<any>) => {
//   // 结束loading
//   endLoading();
//   return response;
// }, error => {
//   // 结束loading
//   endLoading();
//   // 错误提醒
//   return Promise.reject(error);
// })

// export default axios;
