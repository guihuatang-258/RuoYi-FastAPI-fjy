from typing import Annotated

from fastapi import Form, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic_validation_decorator import ValidateFields
from sqlalchemy.ext.asyncio import AsyncSession

from common.annotation.cache_annotation import ApiCache, ApiCacheEvict
from common.annotation.log_annotation import Log
from common.annotation.rate_limit_annotation import ApiRateLimit, ApiRateLimitPreset
from common.aspect.db_session import DBSessionDependency
from common.aspect.interface_auth import UserInterfaceAuthDependency
from common.aspect.pre_auth import CurrentUserDependency, PreAuthDependency
from common.constant import ApiGroup, ApiNamespace
from common.enums import BusinessType
from common.router import APIRouterPro
from common.vo import DataResponseModel, PageResponseModel, ResponseBaseModel
from module_admin.entity.vo.post_vo import DeletePostModel, PostModel, PostPageQueryModel
from module_admin.entity.vo.user_vo import CurrentUserModel
from module_admin.service.post_service import PostService
from utils.common_util import bytes2file_response
from utils.log_util import logger
from utils.response_util import ResponseUtil

# 所有岗位接口共用 /system/post 前缀，并由 PreAuthDependency 检查登录状态。
# 路由级依赖会先解析登录用户，列表接口的权限依赖再检查能否查看岗位列表。
post_controller = APIRouterPro(
    prefix='/system/post', order_num=7, tags=['系统管理-岗位管理'], dependencies=[PreAuthDependency()]
)


@post_controller.get(
    '/list',
    summary='获取岗位分页列表接口',
    description='用于获取岗位分页列表',
    response_model=PageResponseModel[PostModel],
    # 登录后还需要具备岗位列表的操作权限。
    dependencies=[UserInterfaceAuthDependency('system:post:list')],
)
# 列表缓存命中时直接返回结果，跳过下面的 Service 查询。
@ApiCache(namespace=ApiNamespace.SYSTEM_POST_LIST)
async def get_system_post_list(
    request: Request,
    # Query() 把 URL 查询参数绑定为 VO，数据库会话由 FastAPI 依赖注入。
    # Query参数跟在uri的?后面
    post_page_query: Annotated[PostPageQueryModel, Query()],  # *前端传的分页查询参数
    query_db: Annotated[AsyncSession, DBSessionDependency()],  # *FastAPI自动从默认数据源拿到数据库会话
) -> Response:
    # 需要分页
    post_page_query_result = await PostService.get_post_list_services(query_db, post_page_query, is_page=True)
    logger.info('获取成功')

    # 将分页模型展开到响应顶层，前端可直接读取 rows 和 total。
    return ResponseUtil.success(model_content=post_page_query_result)


@post_controller.post(
    '',
    summary='新增岗位接口',
    description='用于新增岗位',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('system:post:add')],
)
# 使用新增场景的字段校验规则。
@ValidateFields(validate_model='add_post')
# 写入接口成功后让相关缓存失效，下次查询会重新读取数据。
@ApiCacheEvict(namespaces=ApiGroup.POST_MUTATION)
# 将本次操作记录为新增岗位的审计日志。
@Log(title='岗位管理', business_type=BusinessType.INSERT)
async def add_system_post(
    request: Request,
    add_post: PostModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],  # *从登录用户信息中自动获取当前登录用户
) -> Response:
    # 从登录用户信息填写创建人和更新人。
    add_post.create_by = current_user.user.user_name
    add_post.update_by = current_user.user.user_name
    add_post_result = await PostService.add_post_services(query_db, add_post)
    logger.info(add_post_result.message)

    return ResponseUtil.success(msg=add_post_result.message)


@post_controller.put(
    '',
    summary='编辑岗位接口',
    description='用于编辑岗位',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('system:post:edit')],
)
@ValidateFields(validate_model='edit_post')
@ApiCacheEvict(namespaces=ApiGroup.POST_MUTATION)
@Log(title='岗位管理', business_type=BusinessType.UPDATE)
async def edit_system_post(
    request: Request,
    edit_post: PostModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    # 编辑时填写本次更新人，保留原来的创建人。
    edit_post.update_by = current_user.user.user_name
    edit_post_result = await PostService.edit_post_services(query_db, edit_post)
    logger.info(edit_post_result.message)

    return ResponseUtil.success(msg=edit_post_result.message)


@post_controller.delete(
    '/{post_ids}',
    summary='删除岗位接口',
    description='用于删除岗位',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('system:post:remove')],
)
@ApiCacheEvict(namespaces=ApiGroup.POST_MUTATION)
@Log(title='岗位管理', business_type=BusinessType.DELETE)
async def delete_system_post(
    request: Request,
    post_ids: Annotated[str, Path(description='需要删除的岗位ID')],  # *前端的path参数
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    # 批量删除时路径参数可以是逗号分隔的 ID，例如 1,2,3，由 Service 拆分处理。
    delete_post = DeletePostModel(post_ids=post_ids)
    delete_post_result = await PostService.delete_post_services(query_db, delete_post)
    logger.info(delete_post_result.message)

    return ResponseUtil.success(msg=delete_post_result.message)


@post_controller.get(
    '/{post_id}',
    summary='获取岗位详情接口',
    description='用于获取指定岗位的详细信息',
    response_model=DataResponseModel[PostModel],
    dependencies=[UserInterfaceAuthDependency('system:post:query')],
)
@ApiCache(namespace=ApiNamespace.SYSTEM_POST_DETAIL)
async def query_detail_system_post(
    request: Request,
    post_id: Annotated[int, Path(description='岗位ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    post_detail_result = await PostService.post_detail_services(query_db, post_id)
    logger.info(f'获取post_id为{post_id}的信息成功')

    # 单条岗位详情放在响应的 data 字段中。
    return ResponseUtil.success(data=post_detail_result)


@post_controller.post(
    '/export',
    summary='导出岗位列表接口',
    description='用于导出当前符合查询条件的岗位列表数据',
    response_class=StreamingResponse,
    responses={
        200: {
            'description': '流式返回岗位列表excel文件',
            'content': {
                'application/octet-stream': {},
            },
        }
    },
    dependencies=[UserInterfaceAuthDependency('system:post:export')],
)
# 按登录用户限制导出频率，避免短时间重复生成文件。
@ApiRateLimit(namespace=ApiNamespace.SYSTEM_POST_EXPORT, preset=ApiRateLimitPreset.USER_RESOURCE_EXPORT)
@Log(title='岗位管理', business_type=BusinessType.EXPORT)
async def export_system_post_list(
    request: Request,
    post_page_query: Annotated[PostPageQueryModel, Form()],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    # 筛选条件来自表单，关闭分页后导出所有符合条件的岗位。
    post_query_result = await PostService.get_post_list_services(query_db, post_page_query, is_page=False)
    post_export_result = await PostService.export_post_list_services(post_query_result)
    logger.info('导出成功')

    # 将生成的 Excel 字节作为流式响应返回给客户端。
    return ResponseUtil.streaming(data=bytes2file_response(post_export_result))
