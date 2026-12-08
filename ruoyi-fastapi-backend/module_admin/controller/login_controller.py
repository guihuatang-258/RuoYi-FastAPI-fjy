import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from common.annotation.cache_annotation import ApiCache, ApiCacheEvict
from common.annotation.log_annotation import Log
from common.annotation.rate_limit_annotation import ApiRateLimit, ApiRateLimitPreset
from common.aspect.db_session import DBSessionDependency
from common.aspect.pre_auth import CurrentUserDependency
from common.constant import ApiGroup, ApiNamespace
from common.enums import BusinessType, RedisInitKeyConfig
from common.router import APIRouterPro
from common.vo import CrudResponseModel, DataResponseModel, DynamicResponseModel, ResponseBaseModel
from config.env import AppConfig, JwtConfig
from exceptions.exception import AuthException
from module_admin.entity.vo.login_vo import (
    LoginToken,
    RouterModel,
    Token,
    UnlockScreenModel,
    UserLogin,
    UserRegister,
)
from module_admin.entity.vo.user_vo import CurrentUserModel, EditUserModel
from module_admin.service.login_service import CustomOAuth2PasswordRequestForm, LoginService, oauth2_scheme
from module_admin.service.user_service import UserService
from utils.jwt_util import JwtUtil
from utils.log_util import logger
from utils.response_util import ResponseUtil
from utils.time_util import TimezoneUtil

login_controller = APIRouterPro(order_num=1, tags=['登录模块'])


@login_controller.post(
    '/login',
    summary='登录接口',
    description='用于用户登录',
    response_model=DynamicResponseModel[LoginToken] | Token,
)
# 登录限流按客户端 IP 计数，滚动 60 秒内最多放行 12 次请求。
@ApiRateLimit(namespace=ApiNamespace.LOGIN, preset=ApiRateLimitPreset.ANON_AUTH_LOGIN)
# 正常登录成功后，让用户资料、菜单路由等相关接口缓存失效，下次查询时重新加载。
@ApiCacheEvict(namespaces=ApiGroup.LOGIN_SUCCESS_MUTATION)
# log_type='login' 将账号、客户端 IP 和登录结果等信息送入登录日志队列。
@Log(title='用户登录', business_type=BusinessType.OTHER, log_type='login')
async def login(
    request: Request,
    # FastAPI 调用表单依赖，用请求体中的字段构造 form_data。
    form_data: Annotated[CustomOAuth2PasswordRequestForm, Depends()],
    # 数据库会话由后端依赖提供，登录校验和更新登录时间共用这个会话。
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    # 验证码是否必填由服务端的系统配置决定。
    captcha_enabled = (
        await request.app.state.redis.get(f'{RedisInitKeyConfig.SYS_CONFIG.key}:sys.account.captchaEnabled') == 'true'
    )
    user = UserLogin(
        user_name=form_data.username,
        password=form_data.password,
        code=form_data.code,
        uuid=form_data.uuid,
        login_info=form_data.login_info,
        captcha_enabled=captcha_enabled,
    )
    # 凭据通过校验后，才用查到的用户信息签发 JWT。
    result = await LoginService.authenticate_user(request, query_db, user)
    access_token_expires = timedelta(minutes=JwtConfig.jwt_expire_minutes)
    session_id = str(uuid.uuid4())
    access_token = await LoginService.create_access_token(
        data={
            'user_id': str(result[0].user_id),
            'user_name': result[0].user_name,
            'dept_name': result[1].dept_name if result[1] else None,
            'session_id': session_id,
            'login_info': user.login_info,
        },
        expires_delta=access_token_expires,
    )
    # 多端登录按会话 ID 存令牌，单端登录按用户 ID 存令牌。JWT 和 Redis 各有自己的有效期。
    if AppConfig.app_same_time_login:
        await request.app.state.redis.set(
            f'{RedisInitKeyConfig.ACCESS_TOKEN.key}:{session_id}',
            access_token,
            ex=timedelta(minutes=JwtConfig.jwt_redis_expire_minutes),
        )
    else:
        # 此方法可实现同一账号同一时间只能登录一次
        await request.app.state.redis.set(
            f'{RedisInitKeyConfig.ACCESS_TOKEN.key}:{result[0].user_id}',
            access_token,
            ex=timedelta(minutes=JwtConfig.jwt_redis_expire_minutes),
        )
    login_update = EditUserModel(user_id=result[0].user_id, login_date=TimezoneUtil.utc_now(), type='status')
    if form_data.locale is not None:
        login_update.locale = form_data.locale
    await UserService.edit_user_services(query_db, login_update)
    logger.info('登录成功')
    # 判断请求是否来自于api文档，如果是返回指定格式的结果，用于修复api文档认证成功后token显示undefined的bug
    if request.headers.get('referer', '').endswith(('docs', 'redoc')):
        return JSONResponse({'access_token': access_token, 'token_type': 'Bearer'})
    return ResponseUtil.success(msg_key='auth.signedIn', dict_content={'token': access_token})


@login_controller.get(
    '/getInfo',
    summary='获取用户信息接口',
    description='用于获取当前登录用户的信息',
    response_model=DynamicResponseModel[CurrentUserModel],
)
async def get_login_user_info(
    request: Request, current_user: Annotated[CurrentUserModel, CurrentUserDependency()]
) -> Response:
    # FastAPI 已通过依赖校验请求令牌并取得当前用户，这里直接整理响应。
    logger.info('获取成功')

    return ResponseUtil.success(model_content=current_user)


@login_controller.get(
    '/getRouters',
    summary='获取用户路由接口',
    description='用于获取当前登录用户的路由信息',
    response_model=DataResponseModel[list[RouterModel]],
)
@ApiCache(namespace=ApiNamespace.LOGIN_USER_ROUTERS)
async def get_login_user_routers(
    request: Request,
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    logger.info('获取成功')
    user_routers = await LoginService.get_current_user_routers(current_user.user.user_id, query_db)

    return ResponseUtil.success(data=user_routers)


@login_controller.post(
    '/unlockscreen',
    summary='解锁屏幕接口',
    description='用于校验当前登录用户密码并解锁屏幕',
    response_model=ResponseBaseModel,
)
@ApiRateLimit(namespace=ApiNamespace.LOGIN_UNLOCK_SCREEN, preset=ApiRateLimitPreset.USER_SECURITY_MUTATION)
async def unlock_screen(
    request: Request,
    unlock_screen_data: UnlockScreenModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    await LoginService.unlock_screen_services(query_db, current_user, unlock_screen_data.password)
    logger.info('解锁成功')

    return ResponseUtil.success(msg_key='auth.unlocked')


@login_controller.post(
    '/register',
    summary='注册接口',
    description='用于用户注册',
    response_model=DataResponseModel[CrudResponseModel],
)
@ApiRateLimit(namespace=ApiNamespace.REGISTER, preset=ApiRateLimitPreset.ANON_AUTH_REGISTER)
@ApiCacheEvict(namespaces=ApiGroup.USER_ENTITY_MUTATION)
async def register_user(
    request: Request,
    user_register: UserRegister,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    user_register_result = await LoginService.register_user_services(request, query_db, user_register)
    logger.info(user_register_result.message)

    return ResponseUtil.success(data=user_register_result, msg=user_register_result.message)


@login_controller.post(
    '/logout',
    summary='退出登录接口',
    description='用于用户退出登录',
    response_model=ResponseBaseModel,
)
@ApiCacheEvict(namespaces=ApiGroup.LOGOUT_MUTATION)
async def logout(request: Request, token: Annotated[str | None, Depends(oauth2_scheme)]) -> Response:
    if not token:
        raise AuthException(data='', message='用户未登录，请先完成登录', msg_key='auth.signInRequired')
    payload = JwtUtil.decode(token, options={'verify_exp': False})
    token_id = payload.get('session_id' if AppConfig.app_same_time_login else 'user_id')
    if not isinstance(token_id, (str, int)) or not token_id:
        raise AuthException(data='', message='用户token不合法', msg_key='auth.invalidToken')
    await LoginService.logout_services(request, str(token_id), token)
    logger.info('退出成功')

    return ResponseUtil.success(msg_key='auth.signedOut')
