from typing import Any, Literal, overload

from sqlalchemy.ext.asyncio import AsyncSession

from common.constant import CommonConstant
from common.vo import CrudResponseModel, PageModel
from exceptions.exception import ServiceException
from i18n.message import I18nMessage
from module_admin.dao.post_dao import PostDao
from module_admin.entity.vo.post_vo import DeletePostModel, PostModel, PostPageQueryModel
from utils.common_util import CamelCaseUtil
from utils.excel_util import ExcelUtil


class PostService:
    """岗位管理模块服务层。"""

    # 这两个overload只是给类型检查器用的，根据is_page参数判断返回值类型
    # True 对应分页模型，False 或省略时对应普通列表，运行时执行下面带函数体的定义。
    @classmethod
    @overload
    async def get_post_list_services(
        cls, query_db: AsyncSession, query_object: PostPageQueryModel, is_page: Literal[True]
    ) -> PageModel[dict[str, Any]]: ...

    @classmethod
    @overload
    async def get_post_list_services(
        cls, query_db: AsyncSession, query_object: PostPageQueryModel, is_page: Literal[False] = False
    ) -> list[dict[str, Any]]: ...

    @classmethod
    async def get_post_list_services(
        cls, query_db: AsyncSession, query_object: PostPageQueryModel, is_page: bool = False
    ) -> PageModel[dict[str, Any]] | list[dict[str, Any]]:
        """
        获取岗位列表信息service。

        :param query_db: orm对象
        :param query_object: 查询参数对象
        :param is_page: 是否开启分页
        :return: 岗位列表信息对象
        """
        post_list_result = await PostDao.get_post_list(query_db, query_object, is_page)

        return post_list_result

    @classmethod
    async def check_post_name_unique_services(cls, query_db: AsyncSession, page_object: PostModel) -> bool:
        """
        检查岗位名称是否唯一service。

        :param query_db: orm对象
        :param page_object: 岗位对象
        :return: 校验结果
        """
        # 新增时还没有岗位 ID，用 -1 占位。编辑时允许查询结果是当前岗位本身。
        post_id = -1 if page_object.post_id is None else page_object.post_id
        post = await PostDao.get_post_detail_by_info(query_db, PostModel(post_name=page_object.post_name))
        if post and post.post_id != post_id:
            return CommonConstant.NOT_UNIQUE
        return CommonConstant.UNIQUE

    @classmethod
    async def check_post_code_unique_services(cls, query_db: AsyncSession, page_object: PostModel) -> bool:
        """
        检查岗位编码是否唯一service。

        :param query_db: orm对象
        :param page_object: 岗位对象
        :return: 校验结果
        """
        # 和名称校验一样，只有编码已被其他岗位占用时才算重复。
        post_id = -1 if page_object.post_id is None else page_object.post_id
        post = await PostDao.get_post_detail_by_info(query_db, PostModel(post_code=page_object.post_code))
        if post and post.post_id != post_id:
            return CommonConstant.NOT_UNIQUE
        return CommonConstant.UNIQUE

    @classmethod
    async def add_post_services(cls, query_db: AsyncSession, page_object: PostModel) -> CrudResponseModel:
        """
        新增岗位信息service。

        :param query_db: orm对象
        :param page_object: 新增岗位对象
        :return: 新增岗位校验结果
        :raises ServiceException: 岗位名称或编码已存在
        :raises Exception: 事务失败并回滚后重新抛出原异常
        """
        if not await cls.check_post_name_unique_services(query_db, page_object):
            raise ServiceException(
                message=f'新增岗位{page_object.post_name}失败，岗位名称已存在',
                msg_key='post.addDuplicateName',
                msg_params={'post_name': str(page_object.post_name)},
            )
        if not await cls.check_post_code_unique_services(query_db, page_object):
            raise ServiceException(
                message=f'新增岗位{page_object.post_name}失败，岗位编码已存在',
                msg_key='post.addDuplicateCode',
                msg_params={'post_name': str(page_object.post_name)},
            )
        try:
            # DAO 执行写入，Service 负责提交事务，写入失败时回滚。
            await PostDao.add_post_dao(query_db, page_object)
            await query_db.commit()
            return CrudResponseModel(is_success=True, message='新增成功', msg_key='common.added')
        except Exception as e:
            await query_db.rollback()
            raise e

    @classmethod
    async def edit_post_services(cls, query_db: AsyncSession, page_object: PostModel) -> CrudResponseModel:
        """
        编辑岗位信息service。

        :param query_db: orm对象
        :param page_object: 编辑岗位对象
        :return: 编辑岗位校验结果
        :raises ServiceException: 岗位不存在
        :raises Exception: 事务失败并回滚后重新抛出原异常
        """
        # 只取请求里实际设置的字段，创建和更新时间交给数据库模型处理。
        edit_post = page_object.model_dump(exclude_unset=True, exclude={
                                           'create_time', 'update_time'})
        post_info = await cls.post_detail_services(query_db, page_object.post_id)
        if post_info.post_id:
            if not await cls.check_post_name_unique_services(query_db, page_object):
                raise ServiceException(
                    message=f'修改岗位{page_object.post_name}失败，岗位名称已存在',
                    msg_key='post.editDuplicateName',
                    msg_params={'post_name': str(page_object.post_name)},
                )
            if not await cls.check_post_code_unique_services(query_db, page_object):
                raise ServiceException(
                    message=f'修改岗位{page_object.post_name}失败，岗位编码已存在',
                    msg_key='post.editDuplicateCode',
                    msg_params={'post_name': str(page_object.post_name)},
                )
            try:
                await PostDao.edit_post_dao(query_db, edit_post)
                await query_db.commit()
                return CrudResponseModel(is_success=True, message='更新成功', msg_key='common.updated')
            except Exception as e:
                await query_db.rollback()
                raise e
        else:
            raise ServiceException(message='岗位不存在', msg_key='post.notFound')

    @classmethod
    async def delete_post_services(cls, query_db: AsyncSession, page_object: DeletePostModel) -> CrudResponseModel:
        """
        删除岗位信息service。

        :param query_db: orm对象
        :param page_object: 删除岗位对象
        :return: 删除岗位校验结果
        :raises Exception: 事务失败并回滚后重新抛出原异常
        :raises ServiceException: 传入岗位id为空
        """
        if page_object.post_ids:
            post_id_list = page_object.post_ids.split(',')
            # 整批删除共用一个事务，其中任何一项失败都会回滚已经执行的删除。
            try:
                for post_id in post_id_list:
                    post = await cls.post_detail_services(query_db, int(post_id))
                    # 仍分配给用户的岗位禁止删除。
                    if (await PostDao.count_user_post_dao(query_db, int(post_id))) > 0:
                        raise ServiceException(
                            message=f'{post.post_name}已分配，不能删除',
                            msg_key='post.assigned',
                            msg_params={'post_name': str(post.post_name)},
                        )
                    await PostDao.delete_post_dao(query_db, PostModel(post_id=post_id))
                await query_db.commit()
                return CrudResponseModel(is_success=True, message='删除成功', msg_key='common.deleted')
            except Exception as e:
                await query_db.rollback()
                raise e
        else:
            raise ServiceException(
                message='传入岗位id为空', msg_key='post.idRequired')

    @classmethod
    async def post_detail_services(cls, query_db: AsyncSession, post_id: int | None) -> PostModel:
        """
        获取岗位详细信息service。

        :param query_db: orm对象
        :param post_id: 岗位id
        :return: 岗位id对应的信息
        """
        # 缺少 ID 或查不到记录时返回空 VO，调用方可通过 post_id 判断是否找到岗位。
        if post_id is None:
            return PostModel()
        post = await PostDao.get_post_detail_by_id(query_db, post_id=post_id)
        result = PostModel(
            **CamelCaseUtil.transform_result(post)) if post else PostModel()

        return result

    @staticmethod
    async def export_post_list_services(post_list: list[dict[str, Any]]) -> bytes:
        """
        导出岗位信息service。

        :param post_list: 岗位信息列表
        :return: 岗位信息对应excel的二进制数据
        """
        # 将接口字段映射为可翻译的 Excel 列标题。
        mapping_dict = {
            'postId': I18nMessage('岗位编号', msg_key='export.postId'),
            'postCode': I18nMessage('岗位编码', msg_key='export.postCode'),
            'postName': I18nMessage('岗位名称', msg_key='export.postName'),
            'postSort': I18nMessage('显示顺序', msg_key='export.displayOrder'),
            'status': I18nMessage('状态', msg_key='export.status'),
            'createBy': I18nMessage('创建者', msg_key='export.createdBy'),
            'createTime': I18nMessage('创建时间', msg_key='export.createdAt'),
            'updateBy': I18nMessage('更新者', msg_key='export.updatedBy'),
            'updateTime': I18nMessage('更新时间', msg_key='export.updatedAt'),
            'remark': I18nMessage('备注', msg_key='export.remark'),
        }

        # 将状态码转为可翻译的显示值，再生成 Excel 文件的字节数据。
        for item in post_list:
            if item.get('status') == '0':
                item['status'] = I18nMessage('正常', msg_key='export.active')
            else:
                item['status'] = I18nMessage('停用', msg_key='export.disabled')
        binary_data = ExcelUtil.export_list2excel(post_list, mapping_dict)

        return binary_data
