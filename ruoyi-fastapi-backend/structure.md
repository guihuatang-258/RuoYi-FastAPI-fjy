这个后端是一个 **按业务模块组织的 FastAPI 应用**。`server.py` 把各模块装到同一个应用上，每个模块内部再按 `controller → service → DAO` 分工。你现在跑起来的 `dev-pg` 环境，用的是这套后端代码，数据库连接由配置指向 Docker 里的 PostgreSQL。

## 后端是怎么启动的

1. **`ruoyi app run --env=dev-pg` 进入 `app.py`。** `config/env.py` 加载 `.env.dev-pg`，`app.py` 编译语言资源，再把监听地址和端口交给 Uvicorn。[app.py](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/app.py:1) · [config/env.py](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/config/env.py:813)
2. **Uvicorn 调用 `server.create_app()` 组装应用。** 这里创建 FastAPI 实例，挂上中间件和异常处理器，然后通过 `RouterRegister` 扫描各模块的 `controller/`，注册内置路由。所以你在岗位控制器里看到的 `APIRouterPro`，就是从这里被挂到应用上的。[server.py](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/server.py:231) · [common/router.py](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/common/router.py:288)
3. **`lifespan` 准备运行资源。** 它在接收请求前初始化 PostgreSQL 和 Redis，预热字典与系统参数缓存，并处理插件和后台任务的启动。应用关闭时也由这里释放资源。[server.py](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/server.py:172)

## 用「岗位列表」看一次请求怎么走

我在你正在运行的 OpenAPI 里确认了这个接口是 `GET /system/post/list`。[本机 Swagger](http://127.0.0.1:9099/docs)

| 执行位置                                                                                                                                                                                                             | 这一层做什么                                                                                                                       |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| [Controller](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/module_admin/controller/post_controller.py:25)                                                                                          | 定义 URL。请求进入后先检查登录和 `system:post:list` 权限，再取得查询参数和数据库会话。这个接口有缓存，命中时可以直接返回已有结果。 |
| [VO](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/module_admin/entity/vo/post_vo.py:74)                                                                                                           | 用 Pydantic 描述接口收发的数据。这里的 `PostPageQueryModel` 承接岗位名称、岗位编码和分页参数。                                     |
| [Service](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/module_admin/service/post_service.py:31)                                                                                                   | 放业务逻辑。列表查询主要委托给 DAO。对比新增岗位，Service 会先检查名称和编码是否重复，再调用 DAO 写入，最后提交事务，出错时回滚。  |
| [DAO](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/module_admin/dao/post_dao.py:72) 和 [DO](/C:/Data/git-repository/RuoYi-FastAPI-fjy/ruoyi-fastapi-backend/module_admin/entity/do/post_do.py:10) | DAO 用 SQLAlchemy 拼接筛选、排序和分页。DO 里的 `SysPost` 定义 Python 字段怎么映射到 PostgreSQL 的 `sys_post` 表。                 |

查完之后，结果沿 `DAO → Service → Controller` 返回，由 `ResponseUtil.success()` 组装成前端收到的分页响应。

## 其他目录怎么找

- **`module_admin/`** 放用户、角色、菜单、岗位、字典等日常管理功能。想看普通增删改查，从这里入手。
- **`module_identity/`** 放 OAuth2、OIDC、单点登录等身份协议。**`module_generator/`** 放代码生成，**`module_task/`** 放可调度的任务函数。
- **`module_plugin/`** 放插件管理接口。**`plugins/core/`** 负责发现、加载和运行插件，AI 等插件的业务代码放在自己的插件目录。
- **`common/`、`config/`、`middlewares/`** 放各模块共用的能力。找鉴权和会话注入看 `common/aspect/`，找数据库或 Redis 看 `config/`，找请求语言、时区或追踪看 `middlewares/`。
- **`sql/` 和 `alembic/`** 分别用于新库初始化和已有库的结构升级。之前给你的 PostgreSQL 开发库建表，用的是 `sql/ruoyi-fastapi-pg.sql`。

顺着 IDE 看代码时，可以直接从岗位控制器的 `get_system_post_list()` 跳到 `PostService.get_post_list_services()`，再跳到 `PostDao.get_post_list()`。这三处连起来，就能看清 URL、权限、业务逻辑和数据库查询分别在哪里。