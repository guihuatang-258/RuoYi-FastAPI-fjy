from typing import Any

from sqlalchemy import delete, func, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from common.vo import PageModel
from module_admin.entity.do.post_do import SysPost
from module_admin.entity.do.user_do import SysUserPost
from module_admin.entity.vo.post_vo import PostModel, PostPageQueryModel
from utils.page_util import PageUtil


class PostDao:
    """岗位管理模块数据库操作层。"""

    @classmethod
    async def get_post_by_id(cls, db: AsyncSession, post_id: int) -> SysPost | None:
        """
        根据岗位id获取在用岗位详细信息。

        :param db: orm对象
        :param post_id: 岗位id
        :return: 在用岗位信息对象
        """
        # 状态 '0' 表示正常。scalars() 取出 ORM 对象，first() 在没有匹配记录时返回 None。
        post_info = (
            (await db.execute(select(SysPost).where(SysPost.post_id == post_id, SysPost.status == '0')))
            .scalars()
            .first()
        )

        return post_info

    @classmethod
    async def get_post_detail_by_id(cls, db: AsyncSession, post_id: int) -> SysPost | None:
        """
        根据岗位id获取岗位详细信息。

        :param db: orm对象
        :param post_id: 岗位id
        :return: 岗位信息对象
        """
        # 管理端按主键查看详情，正常和停用的岗位都能查到。
        post_info = (await db.execute(select(SysPost).where(SysPost.post_id == post_id))).scalars().first()

        return post_info

    @classmethod
    async def get_post_detail_by_info(cls, db: AsyncSession, post: PostModel) -> SysPost | None:
        """
        根据岗位参数获取岗位信息。

        :param db: orm对象
        :param post: 岗位参数对象
        :return: 岗位信息对象
        """
        # 唯一性校验使用精确匹配，参数为空时用 SQL 的 true() 跳过对应筛选。
        post_info = (
            (
                await db.execute(
                    select(SysPost).where(
                        SysPost.post_name == post.post_name if post.post_name else true(),
                        SysPost.post_code == post.post_code if post.post_code else true(),
                        SysPost.post_sort == post.post_sort if post.post_sort else true(),
                    )
                )
            )
            .scalars()
            .first()
        )

        return post_info

    @classmethod
    async def get_post_list(
        cls, db: AsyncSession, query_object: PostPageQueryModel, is_page: bool = False
    ) -> PageModel[dict[str, Any]] | list[dict[str, Any]]:
        """
        根据查询参数获取岗位列表信息。

        :param db: orm对象
        :param query_object: 查询参数对象
        :param is_page: 是否开启分页
        :return: 岗位列表信息对象
        """
        # 编码和名称使用包含匹配，状态使用精确匹配，结果按显示顺序排列。
        query = (
            select(SysPost)
            .where(
                SysPost.post_code.like(
                    f'%{query_object.post_code}%') if query_object.post_code else true(),
                SysPost.post_name.like(
                    f'%{query_object.post_name}%') if query_object.post_name else true(),
                SysPost.status == query_object.status if query_object.status else true(),
            )
            .order_by(SysPost.post_sort)
            .distinct()
        )
        # 开启分页时查询总条数和当前页。关闭分页时返回全部匹配记录供导出使用。
        # PageUtil.paginate去执行数据库查询，返回的是一个PageModel对象
        post_list: PageModel[dict[str, Any]] | list[dict[str, Any]] = await PageUtil.paginate(
            db, query, query_object.page_num, query_object.page_size, is_page
        )

        return post_list

    @classmethod
    async def add_post_dao(cls, db: AsyncSession, post: PostModel) -> SysPost:
        """
        新增岗位数据库操作。

        :param db: orm对象
        :param post: 岗位对象
        :return: 新增的岗位记录
        """
        # 将接口 VO 转为可入库的 ORM 对象，审计时间由 ORM 模型处理。
        db_post = SysPost(
            **post.model_dump(exclude={'create_time', 'update_time'}))
        db.add(db_post)
        # flush() 让 INSERT 在当前事务中执行并取得生成的主键，提交由 Service 负责。
        await db.flush()

        return db_post

    @classmethod
    async def edit_post_dao(cls, db: AsyncSession, post: dict[str, Any]) -> None:
        """
        编辑岗位数据库操作。

        :param db: orm对象
        :param post: 需要更新的岗位字典
        """
        # 参数使用字典列表，SQLAlchemy 会读取其中的 post_id，按主键生成 UPDATE 条件。
        await db.execute(
            update(SysPost),
            [{key: value for key, value in post.items() if key not in {
                'create_time', 'update_time'}}],
        )

    @classmethod
    async def delete_post_dao(cls, db: AsyncSession, post: PostModel) -> None:
        """
        删除岗位数据库操作。

        :param db: orm对象
        :param post: 岗位对象
        """
        # Service 会逐个传入岗位 ID，并在整批删除完成后统一提交。
        await db.execute(delete(SysPost).where(SysPost.post_id.in_([post.post_id])))

    @classmethod
    async def count_user_post_dao(cls, db: AsyncSession, post_id: int) -> int:
        """
        根据岗位id查询岗位关联的用户数量。

        :param db: orm对象
        :param post_id: 岗位id
        :return: 岗位关联的用户数量
        """
        # 统计用户与岗位关联表的记录数，供 Service 判断岗位是否仍分配给用户。
        user_post_count = (
            await db.execute(select(func.count('*')).select_from(SysUserPost).where(SysUserPost.post_id == post_id))
        ).scalar_one()

        return user_post_count
